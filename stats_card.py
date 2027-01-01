from __future__ import annotations
import json
from dataclasses import dataclass, replace
from functools import lru_cache
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont, ImageOps
FONT_FILE = 'msyh.ttc'

@dataclass(frozen=True)
class StatsRow:
    avatar: bytes
    name: str
    thumbnail: bytes | None
    title: str
    count: int

@dataclass(frozen=True)
class TextColumn:
    field: str
    x: int
    width: int
    font_size: int = 34
    align: str = 'lm'
    formatter: str = '{}'
    min_font_size: int = 26

    def value(self, row: StatsRow) -> str:
        return self.formatter.format(getattr(row, self.field))

@dataclass(frozen=True)
class Layout:
    width: int = 1080
    row_height: int = 112
    padding: int = 16
    avatar_size: int = 80
    avatar_x: int = 24
    thumbnail_size: tuple[int, int] = (114, 80)
    thumbnail_x: int = 420
    background: str = 'white'
    text_color: str = '#202226'
    columns: tuple[TextColumn, ...] = (TextColumn('name', 124, 270, 34), TextColumn('title', 554, 365, 32), TextColumn('count', 1056, 124, 34, align='rm', formatter='{}次'))
DEFAULT_LAYOUT = Layout()

@lru_cache(maxsize=32)
def font(size: int):
    try:
        return ImageFont.truetype(FONT_FILE, size)
    except OSError:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()

@lru_cache(maxsize=8)
def _avatar_mask(size: int) -> Image.Image:
    mask = Image.new('L', (size * 4, size * 4))
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    return mask.resize((size, size), Image.Resampling.LANCZOS)

def _draw_text(draw: ImageDraw.ImageDraw, layout: Layout, column: TextColumn, mid: int, value: str) -> None:
    value = ' '.join(str(value).split())
    size = column.font_size
    minimum = min(column.min_font_size, size)
    face = font(size)
    while size > minimum and face.getlength(value) > column.width:
        size -= 1
        face = font(size)
    if face.getlength(value) > column.width:
        end = 0
        while face.getlength(value[:end + 1] + '…') <= column.width:
            end += 1
        value = value[:end] + '…'
    draw.text((column.x, mid), value, layout.text_color, face, anchor=column.align)

def render_leaderboard(rows: list[StatsRow], layout: Layout | None=None) -> bytes:
    if not rows:
        raise ValueError('榜单为空')
    cfg = layout or DEFAULT_LAYOUT
    height = cfg.padding + cfg.row_height * len(rows)
    image = Image.new('RGB', (cfg.width, height), cfg.background)
    draw = ImageDraw.Draw(image)
    mask = _avatar_mask(cfg.avatar_size)
    for index, row in enumerate(rows):
        mid = cfg.row_height * index + cfg.row_height // 2 + cfg.padding // 2
        with Image.open(BytesIO(row.avatar)) as avatar:
            image.paste(ImageOps.fit(avatar.convert('RGB'), (cfg.avatar_size, cfg.avatar_size)), (cfg.avatar_x, mid - cfg.avatar_size // 2), mask)
        if row.thumbnail is not None:
            with Image.open(BytesIO(row.thumbnail)) as boss:
                tile = ImageOps.fit(boss.convert('RGBA'), cfg.thumbnail_size)
                image.paste(tile, (cfg.thumbnail_x, mid - cfg.thumbnail_size[1] // 2), tile)
        for column in cfg.columns:
            _draw_text(draw, cfg, column, mid, column.value(row))
    out = BytesIO()
    image.save(out, 'PNG')
    return out.getvalue()

def layout_from_json(raw: str | None) -> Layout:
    if not raw or not raw.strip():
        return DEFAULT_LAYOUT
    data = json.loads(raw)
    if not isinstance(data, dict):
        return DEFAULT_LAYOUT
    known = {'width', 'row_height', 'padding', 'avatar_size', 'avatar_x', 'thumbnail_size', 'thumbnail_x', 'background', 'text_color'}
    values = {key: data[key] for key in known if key in data}
    if 'thumbnail_size' in values:
        values['thumbnail_size'] = tuple(values['thumbnail_size'])
    columns = data.get('columns')
    if isinstance(columns, list):
        parsed = []
        for item in columns:
            if isinstance(item, dict) and item.get('field'):
                parsed.append(TextColumn(**{k: v for k, v in item.items() if k in TextColumn.__dataclass_fields__}))
        if parsed:
            values['columns'] = tuple(parsed)
    return replace(DEFAULT_LAYOUT, **values) if values else DEFAULT_LAYOUT
