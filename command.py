from __future__ import annotations
import re
from nonebot.adapters import Event
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent, MessageEvent
BOT_NICKNAMES: dict[str, str] = {}

async def _get_bot_nickname(bot: Bot) -> str:
    key = str(bot.self_id)
    if key in BOT_NICKNAMES:
        return BOT_NICKNAMES[key]
    try:
        info = await bot.call_api('get_login_info')
    except Exception:
        return ''
    nickname = ''
    if isinstance(info, dict):
        nickname = str(info.get('nickname') or '').strip()
    if nickname:
        BOT_NICKNAMES[key] = nickname
    return nickname

async def _is_text_addressed(event: MessageEvent, bot: Bot) -> bool:
    if not isinstance(event, GroupMessageEvent):
        return False
    text = event.get_plaintext()
    if '@' not in text:
        return False
    command_index = text.find('#')
    prefix = text[:command_index] if command_index >= 0 else text
    nickname = await _get_bot_nickname(bot)
    candidates = [f'@{bot.self_id}']
    if nickname:
        candidates.append(f'@{nickname}')
    return any((candidate in prefix for candidate in candidates))

def _is_addressed(event: MessageEvent, self_ids: set[str] | None=None) -> bool:
    if isinstance(event, GroupMessageEvent):
        expected = {str(event.self_id)}
        if self_ids:
            expected.update((str(value) for value in self_ids))
        message = getattr(event, 'original_message', None) or event.get_message()
        for segment in message:
            if segment.type == 'at' and str(segment.data.get('qq')) in expected:
                return True
        return False
    return True

def first_command(text: str) -> tuple[str, str] | None:
    index = text.find('#')
    if index < 0:
        return None
    rest = text[index + 1:]
    match = re.match('([^\\s/#]+)', rest)
    if match is None:
        return None
    command = match.group(1).casefold()
    after = rest[match.end():]
    next_slash = after.find('#')
    if next_slash >= 0:
        after = after[:next_slash]
    return (command, after.strip())

def command_rule(*names: str):
    accepted = {name.casefold() for name in names}

    async def matches(event: Event, bot: Bot) -> bool:
        if not isinstance(event, MessageEvent):
            return False
        parsed = first_command(event.get_plaintext())
        if parsed is None or parsed[0] not in accepted:
            return False
        return _is_addressed(event, {str(bot.self_id)}) or await _is_text_addressed(event, bot)
    return matches
