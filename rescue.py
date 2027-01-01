import asyncio
import re
import time
import unicodedata
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from urllib.parse import unquote, urlsplit
import httpx
from nonebot import get_driver, get_plugin_config, logger, on_message
from nonebot.adapters import Event
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent, MessageSegment
from nonebot.plugin import PluginMetadata
from nonebot.rule import Rule
from pydantic import BaseModel, Field
from .card import TIMING, load_boss_page, parse_supporter_html, prewarm as _prewarm_render, raid_image, render_assist_card, render_card, set_catalog, set_cdn_cache
from .catalog import Catalog
from .command import command_rule
from .stats_card import StatsRow, layout_from_json, render_leaderboard
from .stats_db import Leader, code_recorded, leaderboard, record_rescue, save_quest
from .sync import SyncError, ensure_pack, has_catalog

class RescueConfig(BaseModel):
    raid_rescue_enabled: bool = True
    raid_rescue_groups: set[int] = Field(default_factory=set)
    raid_rescue_cookie_file: str = ''
    raid_rescue_uid: str | int = ''
    raid_rescue_version: str | int = ''
    raid_rescue_timeout: float = Field(10, gt=0, allow_inf_nan=False)
    raid_rescue_process_interval: float = Field(1.0, ge=0)
    raid_rescue_repeat_card: bool = False
    raid_rescue_repeat_seconds: int = Field(60, ge=0)
    raid_rescue_search_slots: bool = False
    raid_rescue_stats_enabled: bool = True
    raid_rescue_game_base: str = 'https://game.granbluefantasy.jp/'
    raid_rescue_cdn_base: str = 'https://prd-game-a-granbluefantasy.akamaized.net'
    raid_rescue_user_agent: str = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36'
    raid_rescue_retry_attempts: int = Field(3, ge=1, le=10)
    raid_rescue_retry_delay: float = Field(1.5, ge=0)
    raid_rescue_keepalive_seconds: float = Field(30.0, ge=0)
    raid_rescue_http_max_connections: int = Field(8, ge=1)
    raid_rescue_db_path: str = ''
    raid_rescue_env_file: str = ''
    raid_rescue_card_ui_dir: str = ''
    raid_rescue_browser_path: str = ''
    raid_rescue_cookie_writeback: bool = True
    raid_rescue_version_writeback: bool = True
    raid_rescue_stats_font: str = ''
    raid_rescue_avatar_url: str = 'https://q1.qlogo.cn/g'
    raid_rescue_avatar_size: int = Field(100, ge=1, le=640)
    raid_rescue_stats_command: str = '救援统计'
    raid_rescue_data_server: str = ''
    raid_rescue_data_key: str = ''
    raid_rescue_data_key_file: str = ''
    raid_rescue_data_dir: str = 'data/gbf_raid_rescue'
    raid_rescue_sync_on_start: bool = False
    raid_rescue_sync_force: bool = False
    raid_rescue_sync_timeout: float = Field(30.0, gt=0, allow_inf_nan=False)
    raid_rescue_sync_concurrency: int = Field(8, ge=1, le=64)
    raid_rescue_document_timeout: float = Field(15.0, gt=0, allow_inf_nan=False)
    raid_rescue_images_timeout: float = Field(10.0, gt=0, allow_inf_nan=False)
    raid_rescue_stats_rows: int = Field(10, ge=1, le=100)
    raid_rescue_stats_layout: str = ''
__plugin_meta__ = PluginMetadata(name='碧蓝幻想救援', description='救援码→救援卡', usage='发送 8 位救援码 @机器人 #救援统计', type='application', config=RescueConfig)
config = get_plugin_config(RescueConfig)
GAME = config.raid_rescue_game_base.strip().rstrip('/') + '/'
CHECK = GAME + 'quest/battle_key_check'
USER_AGENT = config.raid_rescue_user_agent.strip() or 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36'
SUPPORTER = re.compile('(?:https://game\\.granbluefantasy\\.jp/)?/?#?/?quest/supporter_raid/([0-9]{1,20})/([0-9]{1,20})/([0-9]{1,20})/([0-9]{1,20})/([0-9]{1,20})/([0-9]{1,20})')
CODE = re.compile('(?<![a-zA-Z0-9_])([0-9a-fA-F]{8})(?![a-zA-Z0-9_])')
URL = re.compile('(?:https?://|www\\.)[!-~]+', re.I)
HINT = re.compile('救援|参战|參戰|参戦|参加ID|battle\\s*id|raid\\s*id', re.I)
BODY_TIMING_THRESHOLD = 0.005
recent: dict[tuple[int, int, str], float] = {}

def _apply_card_configuration() -> None:
    from . import card as card_module
    from . import headless_browser
    from . import stats_card
    cdn = config.raid_rescue_cdn_base.strip().rstrip('/')
    if cdn:
        card_module.CDN_BASE = cdn
    card_ui = config.raid_rescue_card_ui_dir.strip()
    if card_ui:
        card_module.CARD_UI_DIR = Path(card_ui)
        card_module.CARD_TEMPLATE = card_module.CARD_UI_DIR / 'card_template.html'
    headless_browser.set_browser_path(config.raid_rescue_browser_path.strip())
    font = config.raid_rescue_stats_font.strip()
    if font:
        stats_card.FONT_FILE = font
    card_module.DOCUMENT_TIMEOUT = float(config.raid_rescue_document_timeout)
    card_module.CDN_TIMEOUT = float(config.raid_rescue_timeout)
    card_module.set_cdn_cache(Path(config.raid_rescue_data_dir.strip() or 'data/gbf_raid_rescue') / 'cdn' / 'quests')
    card_module.IMAGES_TIMEOUT = float(config.raid_rescue_images_timeout)
_apply_card_configuration()
_catalog_instance: Catalog | None = None

def _data_dir() -> Path:
    return Path(config.raid_rescue_data_dir.strip() or 'data/gbf_raid_rescue')

def _current_catalog() -> Catalog | None:
    global _catalog_instance
    if _catalog_instance is None:
        catalog = Catalog(_data_dir())
        if catalog.loaded:
            _catalog_instance = catalog
            set_catalog(catalog)
    return _catalog_instance

def _sync_data(force: bool=False) -> bool:
    global _catalog_instance
    try:
        ensure_pack(_data_dir(), server=config.raid_rescue_data_server.strip(), key=config.raid_rescue_data_key.strip(), key_file=config.raid_rescue_data_key_file.strip(), timeout=config.raid_rescue_sync_timeout, attempts=config.raid_rescue_retry_attempts, retry_delay=config.raid_rescue_retry_delay, force=force, concurrency=int(config.raid_rescue_sync_concurrency))
    except SyncError as exc:
        logger.warning('救援资料拉取失败 ({})', exc)
        return False
    _catalog_instance = None
    set_catalog(None)
    _current_catalog()
    return True
_GAME_CLIENT: httpx.AsyncClient | None = None
_GAME_CLIENT_LOOP: asyncio.AbstractEventLoop | None = None

def _game_client() -> httpx.AsyncClient:
    global _GAME_CLIENT, _GAME_CLIENT_LOOP
    loop = asyncio.get_running_loop()
    if _GAME_CLIENT is None or _GAME_CLIENT.is_closed or _GAME_CLIENT_LOOP is not loop:
        _GAME_CLIENT = httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=config.raid_rescue_timeout, limits=httpx.Limits(max_connections=int(config.raid_rescue_http_max_connections), max_keepalive_connections=int(config.raid_rescue_http_max_connections), keepalive_expiry=float(config.raid_rescue_keepalive_seconds)))
        _GAME_CLIENT_LOOP = loop
    return _GAME_CLIENT

def _request_label(path: str) -> str:
    if path in ('', '/'):
        return '版本页'
    if path.endswith('battle_key_check'):
        return '校验'
    if '/assist_list/' in path and '/search/' not in path:
        return '列表' + path.rsplit('/', 1)[-1]
    if path.endswith('/assist/search/quest_setting'):
        return '搜索设置'
    if '/assist/search/assist_list/' in path:
        return '搜索栏位'
    if '/supporter_raid/' in path:
        return '页面'
    return path.rsplit('/', 1)[-1] or path

def _record_request_timing(url: str, response: httpx.Response, total: float, trace: list[tuple[float, str]], started: float) -> None:
    timing = TIMING.get()
    if timing is None:
        return
    seen: dict[str, float] = {}
    for moment, name in trace:
        seen.setdefault(name, moment - started)
    connect = None
    if 'connection.connect_tcp.started' in seen and 'connection.connect_tcp.complete' in seen:
        connect = seen['connection.connect_tcp.complete'] - seen['connection.connect_tcp.started']
    tls = None
    if 'connection.start_tls.started' in seen and 'connection.start_tls.complete' in seen:
        tls = seen['connection.start_tls.complete'] - seen['connection.start_tls.started']
    wait = None
    if 'http11.receive_response_headers.started' in seen and 'http11.receive_response_headers.complete' in seen:
        wait = seen['http11.receive_response_headers.complete'] - seen['http11.receive_response_headers.started']
    timing.setdefault('requests', []).append({'label': _request_label(urlsplit(url).path), 'total': total, 'connect': connect, 'tls': tls, 'wait': wait, 'body': max(0.0, total - seen['http11.receive_response_headers.complete']) if wait is not None else None, 'reused': connect is None, 'status': response.status_code})

def _format_timing(timing: dict) -> str:
    parts: list[str] = []
    for record in timing.get('requests', []):
        flags: list[str] = []
        if record.get('status') not in (None, 200):
            flags.append(f"HTTP {record['status']}")
        if record.get('wait') is not None:
            flags.append(f"等待 {record['wait']:.3f}s")
        if record.get('reused'):
            flags.append('复用连接')
        else:
            if record.get('connect') is not None:
                flags.append(f"TCP {record['connect']:.3f}s")
            if record.get('tls') is not None:
                flags.append(f"TLS {record['tls']:.3f}s")
        if record.get('body') is not None and record['body'] >= BODY_TIMING_THRESHOLD:
            flags.append(f"收包 {record['body']:.3f}s")
        parts.append(f"{record['label']} {record['total']:.3f}s({', '.join(flags) or '-'})")
    render_parts: list[str] = []
    for key, label in (('html', 'html'), ('browser', '浏览器'), ('goto', '打开'), ('document', '文档'), ('images', '图片'), ('screenshot', '截图')):
        if key in timing:
            render_parts.append(f'{label} {timing[key]:.3f}s')
    if 'parse' in timing:
        render_parts.append(f"解析 {timing['parse']:.3f}s")
    suffix = f" 版本刷新 {timing['refresh']:.3f}s" if 'refresh' in timing else ''
    return f"命中={timing.get('source') or '无'} 请求[{' | '.join(parts) or '无'}] 渲染[{' / '.join(render_parts) or '无'}]{suffix}"

@dataclass(frozen=True)
class RaidRoute:
    raid_id: str
    quest_id: str
    quest_type: str
    select_bp: str
    is_from_party: str
    entry_type: str

    @property
    def url(self) -> str:
        return f'{GAME}#quest/supporter_raid/{self.raid_id}/{self.quest_id}/{self.quest_type}/{self.select_bp}/{self.is_from_party}/{self.entry_type}'

def extract(text: str) -> str | None:
    text = URL.sub(' ', unicodedata.normalize('NFKC', text)).strip()
    for match in CODE.finditer(text):
        code = match[1]
        if code.isdigit() or code.isalpha():
            if text != code and (not HINT.search(text)):
                continue
        return code.upper()
    return None

def event_code(event: GroupMessageEvent) -> str | None:
    for segment in event.get_message():
        if segment.type == 'text' and (code := extract(segment.data['text'])):
            return code
    return None

def allowed_group(event: Event) -> bool:
    return bool(config.raid_rescue_enabled and isinstance(event, GroupMessageEvent) and (event.user_id != event.self_id) and (not config.raid_rescue_groups or event.group_id in config.raid_rescue_groups))

async def accepts(event: Event) -> bool:
    return allowed_group(event) and bool(event_code(event))
_stats_command = command_rule(config.raid_rescue_stats_command)
STATS_PRIORITY = 2
RESCUE_PRIORITY = 3

async def accepts_stats(event: Event, bot: Bot) -> bool:
    return config.raid_rescue_stats_enabled and allowed_group(event) and await _stats_command(event, bot)
stats = on_message(rule=Rule(accepts_stats), priority=STATS_PRIORITY, block=True)

def quest_info(entry: Leader) -> tuple[str, bytes | None]:
    catalog = _current_catalog()
    title = entry.quest_title
    if catalog is not None:
        page = catalog.boss_page(entry.quest_id)
        if page and page.get('title_cn'):
            title = str(page['title_cn'])
    image = raid_image(entry.quest_id, entry.image_url or None)
    return (title, image)

def _stats_db_path() -> str | None:
    path = str(config.raid_rescue_db_path or '').strip()
    return path or None

async def qq_avatar(client: httpx.AsyncClient, user_id: str) -> bytes:
    response = await client.get(config.raid_rescue_avatar_url.strip() or 'https://q1.qlogo.cn/g', params={'b': 'qq', 'nk': user_id, 's': int(config.raid_rescue_avatar_size)}, follow_redirects=False)
    response.raise_for_status()
    return response.content

async def stats_rows(bot: Bot, group_id: int, leaders: list[Leader]) -> list[StatsRow]:
    async with asyncio.timeout(config.raid_rescue_timeout):
        members = await bot.get_group_member_list(group_id=group_id)
    names = {str(m['user_id']): m['card'].strip() or m['nickname'] for m in members}
    unique = {entry.quest_id: entry for entry in leaders}
    async with httpx.AsyncClient(timeout=config.raid_rescue_timeout, trust_env=False) as client:
        async with asyncio.TaskGroup() as tasks:
            quests = {qid: tasks.create_task(asyncio.to_thread(quest_info, entry)) for qid, entry in unique.items()}
            avatars = [tasks.create_task(qq_avatar(client, entry.user_id)) for entry in leaders]
    rows = []
    for entry, avatar in zip(leaders, avatars):
        title, thumbnail = quests[entry.quest_id].result()
        rows.append(StatsRow(avatar.result(), names[entry.user_id], thumbnail, title, entry.quest_count))
    return rows

@stats.handle()
async def show_stats(bot: Bot, event: GroupMessageEvent) -> None:
    try:
        leaders = await asyncio.to_thread(leaderboard, _stats_db_path(), event.group_id, limit=config.raid_rescue_stats_rows)
        if leaders:
            rows = await stats_rows(bot, event.group_id, leaders)
            layout = layout_from_json(config.raid_rescue_stats_layout)
            image = await asyncio.to_thread(render_leaderboard, rows, layout)
            reply = MessageSegment.image(image)
        else:
            return
    except Exception as exc:
        logger.exception('生成救援榜失败 ({})', type(exc).__name__)
        return
    try:
        await bot.send(event, reply)
    except Exception as exc:
        logger.warning('救援榜发送失败 ({})', type(exc).__name__)

def parse_redirect(payload: object) -> RaidRoute | None:
    if not isinstance(payload, dict) or payload.get('error') or payload.get('popup'):
        return None
    target = payload.get('redirect')
    match = SUPPORTER.fullmatch(target) if isinstance(target, str) else None
    if not match:
        return None
    raid_id, quest_id, quest_type, select_bp, is_from_party, entry_type = match.groups()
    if not int(raid_id) or not int(quest_id):
        return None
    return RaidRoute(raid_id, quest_id, quest_type, select_bp, is_from_party, entry_type)

def _auth_settings() -> tuple[str, str] | None:
    uid = str(config.raid_rescue_uid).strip()
    version = str(config.raid_rescue_version).strip()
    if not config.raid_rescue_cookie_file or uid in ('', '0') or version in ('', '0') or (not re.fullmatch('[0-9]{1,20}', uid)) or (not re.fullmatch('[0-9]{1,20}', version)):
        return None
    return (uid, version)

def _cookie_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = getattr(loop, '_raid_rescue_cookie_lock', None)
    if lock is None:
        lock = asyncio.Lock()
        setattr(loop, '_raid_rescue_cookie_lock', lock)
    return lock

def _parse_cookie_pairs(header: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for part in header.split(';'):
        part = part.strip()
        if not part or '=' not in part:
            continue
        name, value = part.split('=', 1)
        name = name.strip()
        if name:
            pairs.append((name, value.strip()))
    return pairs

def _merge_set_cookie(pairs: list[tuple[str, str]], response: httpx.Response) -> bool:
    changed = False
    for raw in response.headers.get_list('set-cookie'):
        pair = raw.split(';', 1)[0].strip()
        if '=' not in pair:
            continue
        name, value = pair.split('=', 1)
        name = name.strip()
        value = value.strip()
        if not name:
            continue
        found = False
        for index, (old_name, old_value) in enumerate(pairs):
            if old_name == name:
                found = True
                if old_value != value:
                    pairs[index] = (name, value)
                    changed = True
        if not found:
            pairs.append((name, value))
            changed = True
    return changed
_cookie_cache: tuple[str, int, int, str] | None = None

def _cookie_text(pairs: list[tuple[str, str]]) -> str:
    return '; '.join((f'{name}={value}' for name, value in pairs))

def _write_cookie_file(path: str, pairs: list[tuple[str, str]]) -> str:
    target = Path(path)
    text = _cookie_text(pairs)
    temporary = target.with_name(target.name + '.tmp')
    temporary.write_text(text, encoding='utf-8')
    temporary.replace(target)
    return text

async def _read_cookie_text() -> str | None:
    global _cookie_cache
    path = config.raid_rescue_cookie_file
    if not path:
        return None
    try:
        stat = Path(path).stat()
    except OSError:
        stat = None
    cached = _cookie_cache
    if stat is not None and cached is not None and (cached[0] == path) and (cached[1] == stat.st_mtime_ns) and (cached[2] == stat.st_size):
        return cached[3]
    try:
        text = (await asyncio.to_thread(Path(path).read_text, encoding='utf-8-sig')).strip()
    except OSError:
        return None
    if stat is not None:
        _cookie_cache = (path, stat.st_mtime_ns, stat.st_size, text)
    return text

def _remember_cookie(path: str, text: str) -> None:
    global _cookie_cache
    try:
        stat = Path(path).stat()
    except OSError:
        _cookie_cache = None
        return
    _cookie_cache = (path, stat.st_mtime_ns, stat.st_size, text)

def _game_headers(cookie: str, uid: str, version: str) -> tuple[dict[str, str], dict[str, str]]:
    now = int(time.time() * 1000)
    headers = {'Cookie': cookie, 'Referer': GAME, 'X-Requested-With': 'XMLHttpRequest', 'X-VERSION': version, 'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/json', 'User-Agent': USER_AGENT, 'sec-ch-ua': '"Microsoft Edge";v="159", "Not/A)Brand";v="8", "Chromium";v="159"', 'sec-ch-ua-mobile': '?0', 'sec-ch-ua-platform': '"Windows"'}
    return (headers, {'_': str(now), 't': str(now + 1), 'uid': uid})

def _set_cookie_map(response: httpx.Response) -> dict[str, str]:
    updated: dict[str, str] = {}
    for raw in response.headers.get_list('set-cookie'):
        pair = raw.split(';', 1)[0].strip()
        if '=' not in pair:
            continue
        name, value = pair.split('=', 1)
        name = name.strip()
        if name:
            updated[name] = value.strip()
    return updated

async def _store_cookie_updates(updated: dict[str, str]) -> None:
    if not updated or not config.raid_rescue_cookie_writeback:
        return
    try:
        async with _cookie_lock():
            try:
                current = (await asyncio.to_thread(Path(config.raid_rescue_cookie_file).read_text, encoding='utf-8-sig')).strip()
            except OSError:
                current = ''
            current_pairs = _parse_cookie_pairs(current)
            ordered = [(name, updated.get(name, value)) for name, value in current_pairs]
            seen = {name for name, _ in current_pairs}
            ordered += [(name, value) for name, value in updated.items() if name not in seen]
            if ordered == current_pairs:
                return
            text = await asyncio.to_thread(_write_cookie_file, config.raid_rescue_cookie_file, ordered)
            _remember_cookie(config.raid_rescue_cookie_file, text)
    except OSError:
        logger.warning('救援 Cookie 写入失败')

def _persist_game_version(version: str) -> None:
    configured = config.raid_rescue_env_file.strip()
    if configured:
        path = Path(configured)
    else:
        here = Path(__file__).resolve()
        candidates = (Path.cwd() / '.env', here.parent.parent / '.env', here.parent / '.env')
        path = next((item for item in candidates if item.is_file()), candidates[0])
    try:
        text = path.read_text(encoding='utf-8')
    except OSError:
        return
    pattern = '(?m)^\\s*RAID_RESCUE_VERSION\\s*=.*$'
    if re.search(pattern, text):
        updated = re.sub(pattern, f'RAID_RESCUE_VERSION={version}', text)
    else:
        updated = text.rstrip('\n') + f'\nRAID_RESCUE_VERSION={version}\n'
    if updated == text:
        return
    try:
        path.write_text(updated, encoding='utf-8')
    except OSError:
        logger.info('救援 X-VERSION 写回 .env 失败')

async def _game_request(method: str, url: str, *, json_data: dict | None=None) -> httpx.Response | None:
    settings = _auth_settings()
    if settings is None:
        return None
    uid, version = settings
    cookie = await _read_cookie_text()
    if cookie is None:
        return None
    if not cookie or '\n' in cookie or '\r' in cookie:
        return None
    pairs = _parse_cookie_pairs(cookie)
    if not pairs:
        return None
    headers, params = _game_headers(cookie, uid, version)
    request_kwargs: dict = {'params': params, 'headers': headers}
    if json_data is not None:
        request_kwargs['json'] = json_data
    client = _game_client()
    trace: list[tuple[float, str]] = []

    async def record(name: str, info: dict) -> None:
        trace.append((time.perf_counter(), name))
    started = time.perf_counter()
    request = client.build_request(method, url, **request_kwargs)
    request.extensions['trace'] = record
    response = await client.send(request)
    total = time.perf_counter() - started
    client.cookies.clear()
    _record_request_timing(url, response, total, trace, started)
    await _store_cookie_updates(_set_cookie_map(response))
    return response

async def _refresh_game_version() -> bool:
    try:
        async with _cookie_lock():
            cookie = await _read_cookie_text()
            if cookie is None:
                return False
            if not cookie or '\n' in cookie or '\r' in cookie:
                return False
            pairs = _parse_cookie_pairs(cookie)
            if not pairs:
                return False
            headers = {'Cookie': cookie, 'Referer': GAME, 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8', 'Accept-Language': 'ja,en;q=0.8', 'User-Agent': USER_AGENT}
            client = _game_client()
            trace: list[tuple[float, str]] = []

            async def record(name: str, info: dict) -> None:
                trace.append((time.perf_counter(), name))
            started = time.perf_counter()
            request = client.build_request('GET', GAME, headers=headers)
            request.extensions['trace'] = record
            response = await client.send(request, follow_redirects=True)
            total = time.perf_counter() - started
            client.cookies.clear()
            _record_request_timing(GAME, response, total, trace, started)
            timing = TIMING.get()
            if timing is not None:
                timing['refresh'] = timing.get('refresh', 0.0) + total
            try:
                if config.raid_rescue_cookie_writeback and _merge_set_cookie(pairs, response):
                    text = await asyncio.to_thread(_write_cookie_file, config.raid_rescue_cookie_file, pairs)
                    _remember_cookie(config.raid_rescue_cookie_file, text)
            except OSError:
                logger.warning('救援 Cookie 写入失败')
    except (OSError, httpx.HTTPError):
        return False
    match = re.search('"version"\\s*:\\s*"([0-9]{1,20})"', response.text)
    if match is None:
        return False
    version = match.group(1)
    if version == str(config.raid_rescue_version):
        return False
    config.raid_rescue_version = version
    logger.info('救援 X-VERSION 已更新为 {}', version)
    if config.raid_rescue_version_writeback:
        _persist_game_version(version)
    return True
_TRANSIENT_ERRORS = (httpx.ConnectError, httpx.RemoteProtocolError)

async def _game_request_retry(method: str, url: str, *, json_data: dict | None=None, attempts: int | None=None):
    total_attempts = attempts if attempts is not None else max(1, int(config.raid_rescue_retry_attempts))
    delay = max(0.0, float(config.raid_rescue_retry_delay))
    last: Exception | None = None
    for attempt in range(total_attempts):
        try:
            async with asyncio.timeout(config.raid_rescue_timeout):
                return await _game_request(method, url, json_data=json_data)
        except _TRANSIENT_ERRORS as exc:
            last = exc
            logger.info('救援请求瞬时失败 ({})，第 {} 次尝试', type(exc).__name__, attempt + 1)
            if attempt + 1 >= total_attempts:
                break
            await asyncio.sleep(delay)
    assert last is not None
    raise last

async def lookup(code: str):
    try:
        if str(config.raid_rescue_version).strip() in ('', '0'):
            await _refresh_game_version()
        response = await _game_request_retry('POST', CHECK, json_data={'special_token': None, 'battle_key': code})
        if response is None:
            return None
        if response.status_code == 409 and 'output format' in response.text.lower():
            if await _refresh_game_version():
                response = await _game_request_retry('POST', CHECK, json_data={'special_token': None, 'battle_key': code})
                if response is None:
                    return None
        response.raise_for_status()
        return response.json()
    except (OSError, ValueError, httpx.HTTPError) as exc:
        logger.warning('救援校验未完成 ({})', type(exc).__name__)
        return None
_PAGE_STOP_MARKER = b'prt-supporter-list'
_PAGE_STOP_TEXT = 'prt-supporter-list'

def _extract_data(raw: bytes) -> str | None:
    text = raw.decode('utf-8', 'replace')
    key = text.find('"data"')
    if key < 0:
        return None
    colon = text.find(':', key + 6)
    if colon < 0:
        return None
    quote = colon + 1
    while quote < len(text) and text[quote] in ' \t\r\n':
        quote += 1
    if quote >= len(text) or text[quote] != '"':
        return None
    rest = text[quote + 1:]
    end = rest.find('"')
    if end >= 0:
        rest = rest[:end]
    if not rest:
        return None
    html = unquote(rest)
    cut = html.find(_PAGE_STOP_TEXT)
    if cut >= 0:
        html = html[:cut + len(_PAGE_STOP_TEXT)]
    return html or None

async def _fetch_supporter_page_once(route: RaidRoute) -> str | None:
    settings = _auth_settings()
    if settings is None:
        return None
    uid, version = settings
    cookie = await _read_cookie_text()
    if cookie is None:
        return None
    if not cookie or '\n' in cookie or '\r' in cookie:
        return None
    if not _parse_cookie_pairs(cookie):
        return None
    headers, params = _game_headers(cookie, uid, version)
    client = _game_client()
    trace: list[tuple[float, str]] = []

    async def record(name: str, info: dict) -> None:
        trace.append((time.perf_counter(), name))
    url = f'{GAME}quest/content/supporter_raid/{route.raid_id}/{route.select_bp}/{route.is_from_party}'
    started = time.perf_counter()
    request = client.build_request('GET', url, params=params, headers=headers)
    request.extensions['trace'] = record
    response = await client.send(request, stream=True)
    try:
        if response.status_code != 200:
            logger.warning('救援页面获取失败 (HTTP {})', response.status_code)
            total = time.perf_counter() - started
            client.cookies.clear()
            _record_request_timing(url, response, total, trace, started)
            await response.aclose()
            return None
        raw = b''
        async for chunk in response.aiter_bytes():
            raw += chunk
            if _PAGE_STOP_MARKER in raw:
                break
        total = time.perf_counter() - started
        cookies = _set_cookie_map(response)
        await response.aclose()
        client.cookies.clear()
        _record_request_timing(url, response, total, trace, started)
        await _store_cookie_updates(cookies)
    except BaseException:
        try:
            await response.aclose()
        except Exception:
            pass
        client.cookies.clear()
        raise
    html = _extract_data(raw)
    if html is None:
        logger.warning('救援页面响应缺少 data')
    return html

async def fetch_supporter_html(route: RaidRoute) -> str | None:
    total_attempts = max(1, int(config.raid_rescue_retry_attempts))
    delay = max(0.0, float(config.raid_rescue_retry_delay))
    last: Exception | None = None
    for attempt in range(total_attempts):
        try:
            async with asyncio.timeout(config.raid_rescue_timeout):
                return await _fetch_supporter_page_once(route)
        except _TRANSIENT_ERRORS as exc:
            last = exc
            logger.info('救援请求瞬时失败 ({})，第 {} 次尝试', type(exc).__name__, attempt + 1)
            if attempt + 1 >= total_attempts:
                break
            await asyncio.sleep(delay)
        except (OSError, ValueError, httpx.HTTPError) as exc:
            logger.warning('救援页面获取未完成 ({})', type(exc).__name__)
            return None
    assert last is not None
    logger.warning('救援页面获取未完成 ({})', type(last).__name__)
    return None

async def _get_json(url: str):
    try:
        response = await _game_request_retry('GET', url)
        if response is None:
            return None
        if response.status_code != 200:
            logger.info('救援列表获取失败 (HTTP {})', response.status_code)
            return None
        return response.json()
    except (OSError, ValueError, httpx.HTTPError):
        return None

def _match_card(payload, raid_id: str) -> dict | None:
    if not isinstance(payload, dict):
        return None
    for item in payload.get('assist_raids_data') or []:
        if not isinstance(item, dict):
            continue
        raid = item.get('raid') or {}
        if str(raid.get('multi_raid_id') or '') == str(raid_id):
            return item
    return None

async def find_assist_card(route: RaidRoute) -> dict | None:
    payloads = await asyncio.gather(_get_json(f'{GAME}rest/quest/assist_list/0'), _get_json(f'{GAME}rest/quest/assist_list/1'))
    for index, payload in enumerate(payloads):
        card = _match_card(payload, route.raid_id)
        if card is not None:
            timing = TIMING.get()
            if timing is not None:
                timing['source'] = f'列表{index}'
            return card
    if not config.raid_rescue_search_slots:
        return None
    settings = await _get_json(f'{GAME}rest/quest/assist/search/quest_setting')
    if not isinstance(settings, dict):
        return None
    for slot, setting in settings.items():
        if not isinstance(setting, dict) or not setting.get('is_setting'):
            continue
        quest_id = setting.get('quest_id')
        if not quest_id:
            continue
        position = setting.get('set_pos', slot)
        payload = await _get_json(f'{GAME}rest/quest/assist/search/assist_list/{position}/{quest_id}')
        card = _match_card(payload, route.raid_id)
        if card is not None:
            timing = TIMING.get()
            if timing is not None:
                timing['source'] = '搜索栏位'
            return {**card, '_is_search': True}
    return None
rescue = on_message(rule=Rule(accepts), priority=RESCUE_PRIORITY, block=False)

async def _record_stats(event: GroupMessageEvent, code: str, quest_id: str) -> None:

    def work() -> None:
        page = load_boss_page(quest_id)
        title = page.title_cn if page is not None else ''
        record_rescue(_stats_db_path(), event.user_id, code, quest_id, title, group_id=event.group_id)
    try:
        await asyncio.to_thread(work)
    except Exception as exc:
        logger.warning('救援统计写入失败 ({})', type(exc).__name__)

def _queue_state() -> dict:
    loop = asyncio.get_running_loop()
    state = getattr(loop, '_raid_rescue_queue_state', None)
    if state is None:
        state = {'queue': asyncio.Queue(), 'worker': None, 'last': 0.0}
        setattr(loop, '_raid_rescue_queue_state', state)
    return state
_seen_codes: set[str] = set()

def _code_recorded(code: str) -> bool:
    normalized = str(code).strip().upper()
    if not normalized:
        return False
    if config.raid_rescue_stats_enabled:
        return code_recorded(_stats_db_path(), normalized)
    return normalized in _seen_codes

async def _rescue_worker(state: dict) -> None:
    queue = state['queue']
    while True:
        job = await queue.get()
        try:
            interval = float(config.raid_rescue_process_interval)
            if interval > 0:
                wait = interval - (time.monotonic() - state['last'])
                if wait > 0:
                    await asyncio.sleep(wait)
            state['last'] = time.monotonic()
            await _handle_rescue(*job)
        except Exception as exc:
            logger.warning('救援处理失败 ({})', type(exc).__name__)
        finally:
            queue.task_done()

@rescue.handle()
async def respond(bot: Bot, event: GroupMessageEvent) -> None:
    code = event_code(event)
    if not code or not config.raid_rescue_enabled:
        return
    now = time.monotonic()
    key = (event.self_id, event.group_id, code)
    for expired in [k for k, end in recent.items() if end <= now]:
        del recent[expired]
    if key in recent:
        return
    recent[key] = now + config.raid_rescue_repeat_seconds
    state = _queue_state()
    state['queue'].put_nowait((bot, event, code, key))
    if state['worker'] is None or state['worker'].done():
        state['worker'] = asyncio.get_running_loop().create_task(_rescue_worker(state))

async def _handle_rescue(bot: Bot, event: GroupMessageEvent, code: str, key: tuple) -> None:
    started = time.monotonic()
    stamps: dict[str, float] = {}
    timing: dict = {'requests': [], 'source': ''}
    token = TIMING.set(timing)
    try:
        route = parse_redirect(await lookup(code))
        if route is None:
            logger.info('救援校验未完成，耗时 {:.2f}s | {}', time.monotonic() - started, _format_timing(timing))
            return
        if not config.raid_rescue_repeat_card and await asyncio.to_thread(_code_recorded, code):
            logger.info('救援码已记录，跳过重复卡片 | {}', _format_timing(timing))
            return
        stamps['lookup'] = time.monotonic()
        stats_task = asyncio.create_task(_record_stats(event, code, route.quest_id)) if config.raid_rescue_stats_enabled else None
        stamps['stats'] = time.monotonic()
        try:
            writer = partial(save_quest, _stats_db_path(), route.quest_id) if config.raid_rescue_stats_enabled else None
            card, page = await asyncio.gather(find_assist_card(route), fetch_supporter_html(route))
            if stats_task is not None:
                await stats_task
            stamps['fetch'] = time.monotonic()
            if card is not None:
                image = await asyncio.to_thread(render_assist_card, card, on_resolved=writer)
            else:
                if not page:
                    logger.info('救援页面获取失败，耗时 {:.2f}s | {}', time.monotonic() - started, _format_timing(timing))
                    return
                parse_started = time.perf_counter()
                live = parse_supporter_html(page)
                timing['parse'] = time.perf_counter() - parse_started
                if not timing.get('source'):
                    timing['source'] = '页面'
                image = await asyncio.to_thread(render_card, live, quest_id=route.quest_id, quest_type=route.quest_type, raid_id=route.raid_id, on_resolved=writer)
            stamps['render'] = time.monotonic()
        except Exception as exc:
            logger.warning('救援卡片生成失败 ({}) | {}', type(exc).__name__, _format_timing(timing))
            return
        finally:
            if stats_task is not None and (not stats_task.done()):
                stats_task.cancel()
        await bot.send(event, MessageSegment.image(image))
        stamps['send'] = time.monotonic()
        logger.info('救援卡片耗时 {:.2f}s（校验 {:.2f}s / 统计 {:.2f}s / 获取 {:.2f}s / 渲染 {:.2f}s / 发送 {:.2f}s）', stamps['send'] - started, stamps['lookup'] - started, stamps['stats'] - stamps['lookup'], stamps['fetch'] - stamps['stats'], stamps['render'] - stamps['fetch'], stamps['send'] - stamps['render'])
        logger.info('救援明细：{}', _format_timing(timing))
        _seen_codes.add(str(code).upper())
    except BaseException:
        recent.pop(key, None)
        raise
    finally:
        TIMING.reset(token)

async def _prewarm() -> None:
    if not config.raid_rescue_enabled:
        return
    try:
        _game_client()
    except Exception:
        pass
    if config.raid_rescue_sync_on_start or not has_catalog(_data_dir()):
        try:
            await asyncio.to_thread(_sync_data, bool(config.raid_rescue_sync_force))
        except Exception:
            pass
    _current_catalog()
    try:
        await asyncio.to_thread(_prewarm_render)
    except Exception:
        pass
try:
    get_driver().on_startup(_prewarm)
except Exception:
    pass
