from __future__ import annotations
import html as html_lib
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
import httpx
from .raid_painter import Card, artwork, face, paint
logger = logging.getLogger(__name__)
CDN_BASE = 'https://prd-game-a-granbluefantasy.akamaized.net'
PACKAGE_DIR = Path(__file__).resolve().parent
CARD_UI_DIR = PACKAGE_DIR / 'resources' / 'raid-rescue-game'
CARD_FONT = 'msyh.ttc'
_catalog = None
CDN_TIMEOUT = 10.0
_cdn_cache_dir: Path | None = None
_cdn_client: httpx.Client | None = None

def set_cdn_cache(path) -> None:
    global _cdn_cache_dir
    _cdn_cache_dir = Path(path) if path else None

def _fetch_cdn_image(quest_id: str, url: str) -> bytes | None:
    global _cdn_client
    if not url.startswith(('http://', 'https://')):
        return None
    cache = None
    if _cdn_cache_dir is not None and str(quest_id).isdecimal():
        cache = _cdn_cache_dir / f'{quest_id}.png'
        try:
            if cache.is_file():
                return cache.read_bytes()
        except OSError:
            cache = None
    if _cdn_client is None:
        _cdn_client = httpx.Client(timeout=CDN_TIMEOUT, trust_env=False, follow_redirects=True)
    try:
        response = _cdn_client.get(url)
    except httpx.HTTPError:
        return None
    if response.status_code != 200 or not response.content:
        return None
    data = response.content
    if cache is not None:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_bytes(data)
        except OSError:
            pass
    return data

def set_catalog(catalog) -> None:
    global _catalog
    _catalog = catalog

class CardError(Exception):
    pass

@dataclass(frozen=True)
class LiveRaid:
    name: str
    participants: str
    remaining: str
    bp: str
    hp: str
    enemy_id: str | None = None
    hp_percent: float | None = None
    requester: str = ''
    job_icon: str = ''
    bp_use_html: str = ''
    effect_class: str = ''
    campaign: str = ''
    thumbnail: str = ''
    data_bp: str = ''
    viewer_id: str = ''
    buff_name: str = ''
    cjs_id: str = ''
    is_semi: str = ''
    timeline_id: str = ''
    user_id: str = ''
    raid_type: str = ''
    selectable_bp: bool = False
    assist_comment: str = ""

@dataclass(frozen=True)
class BossPage:
    title_cn: str
    title_jp: str
    image: str
    thumbnail_url: str | None
    element: str = ''
    level: str = ''
    participants: str = ''

def _class_text(page: str, class_name: str) -> str | None:
    pattern = '<(?:div|span)\\b[^>]*class=(?:"[^"]*\\b' + re.escape(class_name) + '\\b[^"]*"|\'[^\']*\\b' + re.escape(class_name) + "\\b[^']*')[^>]*>(.*?)</(?:div|span)>"
    match = re.search(pattern, page, re.S | re.I)
    if match is None:
        return None
    text = re.sub('<[^>]+>', '', match.group(1))
    text = ' '.join(html_lib.unescape(text).split())
    return text or None

def _class_value(tag: str, class_name: str) -> str | None:
    match = re.search('class=(?:"([^"]*)"|\'([^\']*)\')', tag, re.I)
    if match is None:
        return None
    classes = (match.group(1) or match.group(2) or '').split()
    for item in classes:
        if re.fullmatch(f'{re.escape(class_name)}(?:-\\d+)?', item):
            return item
    return None

def _img_src(page: str, class_name: str) -> str | None:
    for tag in re.findall('<img\\b[^>]*>', page, re.I):
        cls = re.search('class=(?:"([^"]*)"|\'([^\']*)\')', tag, re.I)
        classes = '' if cls is None else cls.group(1) or cls.group(2) or ''
        if cls is None or not re.search(f'\\b{re.escape(class_name)}\\b', classes):
            continue
        src = re.search('\\bsrc=(?:"([^"]+)"|\'([^\']+)\')', tag, re.I)
        if src:
            return html_lib.unescape(src.group(1) or src.group(2)).strip()
    return None

def _raw_use_ap(page: str) -> str:
    match = re.search('<div\\b[^>]*class=(?:"[^"]*\\bprt-use-ap\\b[^"]*"|\'[^\']*\\bprt-use-ap\\b[^\']*\')[^>]*>.*?</div>', page, re.S | re.I)
    return match.group(0) if match else ''

def _effect_class(page: str) -> str:
    for tag in re.findall('<div\\b[^>]*>', page, re.I):
        cls = _class_value(tag, 'ico-effect')
        if cls:
            return cls
    return ''

def _root_attrs(page: str) -> dict[str, str]:
    match = re.search('<div\\b[^>]*class=(?:"[^"]*\\bbtn-multi-raid\\b[^"]*"|\'[^\']*\\bbtn-multi-raid\\b[^\']*\')[^>]*>', page, re.S | re.I)
    if match is None:
        return {}
    attrs: dict[str, str] = {}
    for name, value in re.findall('data-([a-z0-9-]+)="([^"]*)"', match.group(0), re.I):
        attrs[name.lower()] = html_lib.unescape(value)
    return attrs

def _enemy_id(page: str) -> str | None:
    for tag in re.findall('<img\\b[^>]*>', page, re.I):
        if not re.search('class="[^"]*\\bimg-enemy\\b', tag, re.I):
            continue
        src = re.search('src="([^"]+)"', tag, re.I)
        if src:
            found = re.search('/enemy/[^/]+/([0-9]+)\\.[a-z0-9]+', src.group(1), re.I)
            if found:
                return found.group(1)
    return None

def parse_supporter_html(page: str) -> LiveRaid:
    name = _class_text(page, 'txt-raid-name')
    participants = _class_text(page, 'prt-flees-in')
    remaining = _class_text(page, 'prt-remaining-time')
    if not name or not participants or (not remaining):
        raise CardError('页面缺少副本名称、参战人数或剩余时间')
    campaign = _class_text(page, 'txt-half-campaign') or ''
    use_ap = _raw_use_ap(page)
    gauge = re.search('<div\\b[^>]*class="[^"]*\\bprt-raid-gauge-inner\\b[^"]*"[^>]*style="[^"]*width:\\s*([0-9]+(?:\\.[0-9]+)?)%', page, re.I)
    hp_percent = float(gauge.group(1)) if gauge else None
    hp = f'{hp_percent:g}%' if hp_percent is not None else '—'
    if '1/2' in campaign or '半' in campaign:
        bp = 'BP 减半'
    elif campaign:
        bp = campaign
    elif use_ap:
        ap = re.search('\\bdata-ap="([^"]+)"', use_ap, re.I)
        amax = re.search('\\bdata-ap-max="([^"]+)"', use_ap, re.I)
        bp = f'BP {ap.group(1)}/{amax.group(1)}' if ap and amax else 'BP --'
    else:
        bp = 'BP --'
    requester = _class_text(page, 'txt-request-name')
    if not requester:
        request_text = _class_text(page, 'txt-request')
        if request_text:
            requester = request_text.removesuffix('からの救援依頼').strip()
    roots = _root_attrs(page)
    return LiveRaid(
        selectable_bp=bool(_class_text(page, 'prt-select-bp')),
        assist_comment=_class_text(page, 'txt-assist-comment') or '', name=name, participants=participants, remaining=remaining, bp=bp, hp=hp, enemy_id=_enemy_id(page), hp_percent=hp_percent, requester=requester or '', job_icon=_img_src(page, 'img-job-icon') or '', bp_use_html=use_ap, effect_class=_effect_class(page), campaign=campaign, thumbnail=_img_src(page, 'img-raid-thumbnail') or '', data_bp=roots.get('bp', ''), viewer_id=roots.get('viewer-id', ''), buff_name=roots.get('buff-name', ''), cjs_id=roots.get('cjs-id', ''), is_semi=roots.get('is-semi', ''), timeline_id=roots.get('timeline-id', ''), user_id=roots.get('user-id', ''), raid_type=roots.get('raid-type', ''))

def thumbnail_url(image: str | None) -> str | None:
    if not image:
        return None
    value = image.strip()
    if value.startswith(('http://', 'https://')):
        return value
    match = re.fullmatch('Summon_(\\d+)_([A-Za-z0-9_]+)', value)
    if match is None:
        return None
    return f'{CDN_BASE}/assets/img/sp/assets/summon/qm/{match.group(1)}_{match.group(2)}.png'

def load_boss_page(quest_id: str) -> BossPage | None:
    if _catalog is None:
        return None
    row = _catalog.boss_page(quest_id)
    if not row:
        return None
    image = str(row.get('image') or '').strip()
    title = str(row.get('title_cn') or '').removeprefix('Boss/').strip()
    if not title:
        return None
    return BossPage(title_cn=title, title_jp=str(row.get('title_jp') or '').strip(), image=image, thumbnail_url=thumbnail_url(image), element=str(row.get('element') or '').strip(), level=str(row.get('level') or '').strip(), participants=str(row.get('participants') or '').strip())
_RAID_SUFFIXES = (('討伐戦', '讨伐战'), ('降臨戦', '降临战'), ('撃滅戦', '击灭战'))
_HARD_SUFFIX = re.compile('\\s*[（(]\\s*HARD\\s*[)）]\\s*$', re.I)
_SHADE_SUFFIX = re.compile('_shade(?=\\.(?:png|jpe?g|webp)(?:$|\\?))', re.I)

def _translate_raid_suffix(title: str) -> str:
    for jp, cn in _RAID_SUFFIXES:
        if title.endswith(jp):
            return title[:-len(jp)] + cn
    return title

def _english_raid(quest_id: str) -> dict | None:
    if _catalog is None:
        return None
    row = _catalog.raid_battle(quest_id)
    return dict(row) if row else None

def _english_raid_redirect(name_en: str) -> bool:
    return bool(_catalog is not None and name_en and _catalog.primarch_redirect(name_en))

def _cn_raid_name(chapter_name: str, display_name: str) -> dict | None:
    if _catalog is None:
        return None
    rows = _catalog.summon_names()
    best = None
    for row in rows:
        jp = str(row.get('name_jp') or '').strip()
        if jp and chapter_name.startswith(jp):
            if best is None or len(jp) > len(best['name_jp']):
                best = {'id': str(row.get('id') or ''), 'name': str(row.get('name') or ''), 'name_jp': jp, 'name_en': str(row.get('name_en') or '')}
    if best is not None:
        return best
    english = re.sub('\\s*\\(Raid\\)\\s*$', '', display_name).strip().casefold()
    if not english:
        return None
    for row in rows:
        if str(row.get('name_en') or '').strip().casefold() == english:
            return {'id': str(row.get('id') or ''), 'name': str(row.get('name') or ''), 'name_jp': str(row.get('name_jp') or ''), 'name_en': str(row.get('name_en') or '')}
    return None

def _hard_base_page(chapter_name: str) -> dict | None:
    match = _HARD_SUFFIX.search(chapter_name)
    if match is None or _catalog is None:
        return None
    base = chapter_name[:match.start()].rstrip()
    if not base:
        return None
    row = _catalog.dungeon_page(base)
    if not row:
        return None
    title = str(row.get('title') or '').removeprefix('Boss/').strip()
    if not title:
        return None
    image = _normalise_boss_image(row.get('image'))
    image_url = f'{CDN_BASE}/assets/img/sp/assets/summon/qm/{image}.png' if image else None
    return {'title': title + '(HARD)', 'image_url': image_url, 'display_name': '', 'battle_title': ''}

def load_raid_fallback(quest_id: str, chapter_name: str) -> dict | None:
    hard = _hard_base_page(chapter_name)
    if hard is not None:
        return hard
    english = _english_raid(quest_id)
    if english is None:
        summon = _cn_raid_name(chapter_name, '')
        if summon and chapter_name.endswith('への挑戦') and _english_raid_redirect(summon['name_en']):
            return {'title': summon['name'] + '的试炼', 'image_url': f"{CDN_BASE}/assets/img/sp/assets/summon/qm/{summon['id']}_multi.png", 'display_name': summon['name_en'], 'battle_title': ''}
        return None
    summon = _cn_raid_name(chapter_name, english['display_name'])
    title = None
    if summon and summon['name_jp'] and chapter_name.startswith(summon['name_jp']):
        title = _translate_raid_suffix(chapter_name.replace(summon['name_jp'], summon['name'], 1))
    if not title and summon and (not chapter_name):
        suffix = '讨伐战' if 'Showdown' in english['battle_title'] else ''
        title = summon['name'] + suffix
    if not title:
        title = chapter_name or None
    return {'title': title, 'image_url': english.get('image_url'), 'display_name': english['display_name'], 'battle_title': english['battle_title']}

def raid_image(quest_id: str, image_url: str | None=None) -> bytes | None:
    if _catalog is not None:
        data = _catalog.image(quest_id)
        if data is not None:
            return data
    if image_url:
        return _fetch_cdn_image(quest_id, image_url)
    return None

def _normalise_boss_image(value: object) -> str:
    image = str(value or '').strip()
    if not image:
        return ''
    if image.startswith(('http://', 'https://')):
        return _SHADE_SUFFIX.sub('', image)
    if image.startswith('Summon_'):
        image = image[len('Summon_'):]
    if image.endswith('.png'):
        image = image[:-4]
    if image.endswith('_shade'):
        image = image[:-len('_shade')]
    if re.fullmatch('\\d+', image):
        return ''
    if not re.fullmatch('[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+', image):
        return ''
    if image.startswith('BattleRaid_'):
        return ''
    return image

def _job_id(value: str) -> str:
    match = re.search('/(\\d+)\\.png(?:$|\\?)', value or '')
    return match.group(1) if match else '0'

def _participants(value: str) -> tuple[str, str]:
    match = re.match('\\s*(\\d+)\\s*/\\s*(\\d+)', value or '')
    return (match.group(1), match.group(2)) if match else ('0', '0')

def _use_ap_info(value: str) -> tuple[str, str, bool]:
    ap = re.search('\\bdata-ap="(\\d+)"', value or '')
    amax = re.search('\\bdata-ap-max="(\\d+)"', value or '')
    cls = re.search('class=(?:"([^"]*)"|\'([^\']*)\')', value or '')
    classes = cls.group(1) or cls.group(2) or '' if cls else ''
    return (ap.group(1) if ap else '0', amax.group(1) if amax else '0', 'decreased' in classes)

def _card_from_live(live: LiveRaid, *, quest_id: str, quest_type: str, raid_id: str) -> dict:
    ap, amax, unpopular = _use_ap_info(live.bp_use_html)
    campaign = live.campaign or ''
    if (ap, amax) == ('0', '0'):
        match = re.search('BP\\s*(\\d)/(\\d)', campaign)
        if match:
            ap, amax = (match.group(1), match.group(2))
        elif '半' in campaign:
            ap, amax = ('1', '2')
    member, limit = _participants(live.participants)
    return {'chapter_name': live.name, 'boss_image': _normalise_boss_image(live.thumbnail), 'called_user_name': live.requester, 'owner_job_id': _job_id(live.job_icon), 'member_count': member, 'assist_user_limit': limit, 'boss_hp_width': live.hp_percent if live.hp_percent is not None else 0, 'remaining_time': live.remaining, 'used_battle_point': ap, 'used_battle_point_max': amax, 'is_half': bool(campaign), 'is_unpopular': unpopular, 'is_adddrop': live.effect_class == 'ico-effect-5', 'is_beginner': False, 'is_same_guild': False, 'is_friend': False, 'is_trial_multi': False, 'is_semi': live.is_semi, 'is_complete_perfection_proof': False, 'bp_select_type': 2 if live.selectable_bp else 1, 'buff_name': live.buff_name, 'cjs_id': live.cjs_id, 'data-raid-type': live.raid_type or '1', 'is_search': False, 'is_bonus': False, '_effect_class': '' if live.effect_class == 'ico-effect-5' else live.effect_class, 'raid': {'multi_raid_id': raid_id, 'quest_id': quest_id, 'quest_type': quest_type, 'multi_raid_timeline_id': live.timeline_id, 'user_id': live.user_id, 'viewer_id': live.viewer_id, 'assist_comment': live.assist_comment}}
QuestWriter = Callable[[str, str], None]

def _build_card(item: dict, *, on_resolved: QuestWriter | None=None) -> Card:
    raid = item.get('raid') or {}
    quest_id = str(raid.get('quest_id') or '')
    static = load_boss_page(quest_id)
    chapter_name = str(item.get('chapter_name') or '')
    static_image = _normalise_boss_image(static.image) if static else ''
    fallback = load_raid_fallback(quest_id, chapter_name) if quest_id and (static is None or not static_image) else None
    title = static.title_cn if static else (fallback or {}).get('title') or chapter_name
    if not title:
        title = chapter_name
    image = _normalise_boss_image(item.get('boss_image'))
    if not image and static_image:
        image = static_image
    if not image and fallback:
        image = fallback['image_url'] or ''
    is_trial = bool(item.get('is_trial_multi'))
    path = 'quest/assets/lobby/' if is_trial else 'assets/summon/qm/'
    if image and (not image.startswith(('http://', 'https://'))):
        image = f'{CDN_BASE}/assets/img/sp/{path}{image}.png'
    if on_resolved is not None:
        on_resolved(title, image)
    thumbnail = raid_image(quest_id, image)
    return Card(item, title, thumbnail)

def prewarm() -> None:
    artwork(CARD_UI_DIR / 'assets')
    for size in (18, 20, 22):
        face(CARD_FONT, size)

def render_assist_card(item: dict, *, on_resolved: QuestWriter | None=None) -> bytes:
    card = _build_card(item, on_resolved=on_resolved)
    return paint(card, CARD_UI_DIR / 'assets', CARD_FONT, None)

def render_card(live: LiveRaid, *, quest_id: str, quest_type: str, raid_id: str, on_resolved: QuestWriter | None=None) -> bytes:
    item = _card_from_live(live, quest_id=quest_id, quest_type=quest_type, raid_id=raid_id)
    return render_assist_card(item, on_resolved=on_resolved)
