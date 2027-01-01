from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageDraw, ImageFont, ImageOps


@dataclass(frozen=True)
class Card:
    item: dict
    title: str
    thumbnail: bytes | None


@lru_cache(maxsize=16)
def face(font, size):
    return ImageFont.truetype(font, size)


@lru_cache(maxsize=96)
def lettering(font, text, width, size, color, outline, stroke):
    text = ' '.join(text.split())
    f = face(font, size)
    if f.getlength(text) > width:
        size = max(14, int(size * width / f.getlength(text)))
        f = face(font, size)
        if f.getlength(text) > width:
            lo, hi = 0, len(text)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if f.getlength(text[:mid] + '…') <= width:
                    lo = mid
                else:
                    hi = mid - 1
            text = text[:lo] + '…'
    left, top, right, bottom = f.getbbox(text, anchor='lm', stroke_width=stroke)
    tile = Image.new('RGBA', (right-left, bottom-top))
    ImageDraw.Draw(tile).text((-left, -top), text, color, f, anchor='lm',
                              stroke_width=stroke, stroke_fill=outline)
    return tile, left, top, round(f.getlength(text))


def pill(top, bottom):
    bar = ImageOps.colorize(Image.linear_gradient('L').resize((140, 40)), top, bottom)
    mask = Image.new('L', (560, 160))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 559, 159), 80, fill=255)
    bar.putalpha(mask.resize(bar.size, Image.Resampling.LANCZOS))
    return bar


ICONS = {'hp': (182, 16),
 'time': (34, 34),
 'enemy': (34, 34),
 'full': (18, 18),
 'empty': (18, 18),
 'enter': (112, 36),
 'is_beginner': (90, 36),
 'is_same_guild': (82, 44),
 'is_friend': (112, 36),
 'bonus': (52, 52),
 'people': (34, 34),
 1: (32, 32),
 2: (32, 32),
 3: (32, 32),
 4: (32, 32),
 5: (43, 32)}


@lru_cache(maxsize=2)
def artwork(assets):
    with Image.open(assets / 'bnr_assist_normal_s.png') as bg:
        base = Image.new('RGB', (606, 162), 'white')
        layer = bg.convert('RGBA')
        base.paste(layer, (0, 0), layer)
    extended = Image.new('RGB', (606, 192))
    extended.paste(base)
    extended.paste(base.crop((0, 110, 606, 140)), (0, 140))
    extended.paste(base.crop((0, 140, 606, 162)), (0, 170))
    tiles = dict(normal=base, comment=extended, bp=pill('#515051', '#1c1616'),
                 discount=pill('#f0d985', '#8a6e15'))
    with Image.open(assets / 'raid_icons.png') as sheet:
        y = 0
        for key, (width, height) in ICONS.items():
            tiles[key] = sheet.crop((0, y, width, y+height))
            y += height
    return tiles


@lru_cache(maxsize=32)
def portrait(data):
    with Image.open(BytesIO(data)) as src:
        tile = ImageOps.fit(src.convert('RGBA'), (182, 130), Image.Resampling.LANCZOS)
    mask = Image.new('L', tile.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 181, 129), 4, fill=255)
    tile.putalpha(Image.composite(tile.getchannel('A'), Image.new('L', tile.size), mask))
    return tile


@lru_cache(maxsize=32)
def job_icon(path):
    with Image.open(path) as src:
        return ImageOps.contain(src.convert('RGBA'), (24, 24), Image.Resampling.LANCZOS)


def effects(item):
    if item.get('is_guild_invite') and item.get('is_teamraid'):
        levels = {int(b['boost_id']): b['level'] for b in item['boost']} if item.get('is_boost') else {}
        for i in (1, 2):
            yield i, levels.get(i, 0)
    for i, key in ((3, 'start_bonus_action_param'), (4, 'start_assist_bonus_action_param')):
        level = int(item.get(key, 0))
        if level > 0:
            yield i, level
    if item.get('is_adddrop'):
        yield 5, ''
    if item.get('_effect_class'):
        yield int(item['_effect_class'].removeprefix('ico-effect-')), ''


def paint(card, assets: Path, font, timing):
    t = perf_counter()
    a = artwork(assets)
    item = card.item
    comment = item['raid'].get('assist_comment', '')
    canvas = a['comment' if comment else 'normal'].copy()
    draw = ImageDraw.Draw(canvas)

    def paste(tile, x, y):
        canvas.paste(tile, (x, y), tile)

    def text(x, y, value, width, size=20, color='#fff3e5', outline='#180b07', stroke=1):
        tile, left, top, advance = lettering(font, value, width, size, color, outline, stroke)
        paste(tile, x+left, y+top)
        return x+advance

    if card.thumbnail is not None:
        paste(portrait(card.thumbnail), 8, 14)
    if item.get('is_bonus'):
        paste(a['bonus'], 8, 92)
    if item.get('is_trial_multi'):
        draw.rounded_rectangle((8, 14, 90, 40), 4, '#30285b', '#f7d999')
        text(15, 27, 'TRIAL', 69, 17)
    right = 562
    for icon, level in reversed(list(effects(item))):
        tile = a[icon]
        right -= tile.width
        paste(tile, right, 14)
        if level != '':
            text(right+4, 37, str(level), 28, 15, '#fff794')
        right -= 3
    text(196, 29, card.title, right-199, 20)
    text(196, 71, 'HP', 33, 20, '#fff7ef', '#c73636', 2)
    paste(a['hp'], 230, 62)
    percent = float(item.get('boss_hp_width', 0))
    if not 0 <= percent <= 100:
        raise ValueError('HP percentage outside 0–100')
    hp = round(166 * percent / 100)
    if hp:
        for dy, color in enumerate(('#ffa47e', '#f6bbbb', '#df5145', '#661515', '#9b2920', '#d74034')):
            draw.line((234, 66+dy, 233+hp, 66+dy), color)

    if str(item.get('data-raid-type', '1')) == '0':
        paste(a['enter'], 436, 52)
    else:
        reduced = item.get('is_unpopular')
        paste(a['discount' if reduced else 'bp'], 422, 50)
        if str(item.get('bp_select_type', 1)) == '2':
            text(449, 69, 'BP選択式', 90)
        else:
            used = int(item.get('used_battle_point', 0))
            n = max(used, int(item.get('used_battle_point_max', 0))) if used else 0
            step = min(22, 100 // n) if n else 0
            x = 476 - n*step//2 if used else 470
            text(x, 69, 'BP' if used else 'BP 0', 35 if used else 60, 20,
                 '#201509' if reduced else '#fff6ec', '#ffe394' if reduced else '#1c1616')
            for i in range(n):
                paste(a['full' if i < used else 'empty'], x+32+i*step, 60)
    if item.get('is_half'):
        text(496, 101, 'BP 1/2', 64, 20, '#ffff5f', '#150f0f', 2)

    alive = int(item.get('boss_count_alive', 0))
    multiple = int(item.get('boss_count', 1)) > 1 and alive > 0
    paste(a['people'], 188, 78)
    people = f"{item.get('member_count', 0)}/{item.get('assist_user_limit', 0)}"
    end = text(222, 94, people, 51 if multiple else 72, 20 if multiple else 22, '#f2faff', '#258eb5', 2)
    clock = end + (3 if multiple else 16)
    paste(a['time'], clock, 78)
    text(clock+35, 94, item.get('remaining_time', ''), (372 if multiple else 419)-clock-35,
         22, '#f2faff', '#258eb5', 2)
    if multiple:
        paste(a['enemy'], 372, 78)
        text(404, 94, str(alive), 17, 18, '#fff3e5', '#c73636', 2)

    x, right = 196, 562
    if item.get('is_complete_perfection_proof'):
        text(x, 130, '★', 22, 20, '#ffe894')
        x += 24
    job = assets / f"job_{int(item.get('owner_job_id', 0))}.png"
    if job.is_file():
        tile = job_icon(job)
        paste(tile, x, 132-tile.height//2)
        x += 32
    for key in ('is_beginner', 'is_same_guild', 'is_friend'):
        if item.get(key):
            tile = a[key]
            right -= tile.width
            paste(tile, right, 130-tile.height//2)
            right -= 4
            break
    text(x, 130, item.get('called_user_name', '')+'からの救援依頼', right-x, 18, '#d9d3bf', '#150f0f', 2)
    if comment:
        draw.rounded_rectangle((12, 146, 560, 171), 5, '#280f0d')
        text(20, 157, comment, 531, 18)
    out = BytesIO()
    drawn = perf_counter()
    canvas.save(out, 'PNG', compress_level=2)
    if timing is not None:
        timing['draw'] = drawn-t
        timing['png'] = perf_counter()-drawn
    return out.getvalue()
