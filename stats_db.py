from __future__ import annotations
import json
import sys
import time
from dataclasses import dataclass
from .storage import transaction

def record_rescue(db_path: str | None, user_id: str | int, code: str, quest_id: str | int, quest_title: str='', *, group_id: int | str) -> bool:
    group = str(group_id).strip()
    if not group.isdecimal() or int(group) <= 0:
        raise ValueError('缺少有效群号')
    user = str(user_id).strip()
    quest = str(quest_id).strip()
    normalized = str(code).strip().upper()
    if not user or not quest or (not normalized):
        raise ValueError('缺用户、副本或救援码')
    title = str(quest_title or '').strip()
    with transaction(db_path, write=True) as connection:
        now = time.time()
        cursor = connection.execute('\n            insert into rescue_codes\n                (group_id, code, user_id, quest_id, quest_title, first_seen_at)\n            values (?, ?, ?, ?, ?, ?) on conflict(code) do nothing\n            ', (group, normalized, user, quest, title, now))
        if cursor.rowcount == 0:
            return False
        connection.execute("\n            insert into user_quest_counts\n                (group_id, user_id, quest_id, quest_title, count, first_count_at, last_count_at)\n            values (?, ?, ?, ?, 1, ?, ?)\n            on conflict(group_id, user_id, quest_id) do update set\n                count = count + 1,\n                quest_title = case\n                    when excluded.quest_title != '' then excluded.quest_title\n                    else quest_title\n                end,\n                last_count_at = excluded.last_count_at\n            ", (group, user, quest, title, now, now))
    return True

def get_counts(db_path: str | None=None, *, user_id: str | int | None=None) -> list[dict]:
    with transaction(db_path) as connection:
        if user_id is None:
            rows = connection.execute('\n                select group_id, user_id, quest_id, quest_title, count,\n                       first_count_at, last_count_at\n                from user_quest_counts\n                order by count desc, last_count_at desc\n                ').fetchall()
        else:
            rows = connection.execute('\n                select group_id, user_id, quest_id, quest_title, count,\n                       first_count_at, last_count_at\n                from user_quest_counts\n                where user_id = ?\n                order by count desc, last_count_at desc\n                ', (str(user_id),)).fetchall()
    return [dict(row) for row in rows]

def save_quest(db_path: str | None, quest_id: str, title: str, image_url: str) -> None:
    with transaction(db_path, write=True) as connection:
        connection.execute('\n            insert into rescue_quests (quest_id, title, image_url) values (?, ?, ?)\n            on conflict(quest_id) do update set title=excluded.title, image_url=excluded.image_url\n            ', (quest_id, title, image_url))

@dataclass(frozen=True)
class Leader:
    user_id: str
    total: int
    quest_id: str
    quest_title: str
    quest_count: int
    image_url: str = ''

def leaderboard(db_path: str | None, group_id: int | str, *, limit: int=10) -> list[Leader]:
    group = str(group_id)
    top = max(1, int(limit))
    with transaction(db_path) as connection:
        rows = connection.execute("\n            with totals as (\n                select user_id, sum(count) as total, max(last_count_at) as reached\n                from user_quest_counts\n                where group_id = ?\n                group by user_id\n                order by total desc, reached, user_id\n                limit ?\n            ),\n            best as (\n                select u.user_id, u.quest_id, u.quest_title, u.count,\n                       row_number() over (\n                           partition by u.user_id\n                           order by u.count desc, u.last_count_at, u.quest_id\n                       ) as pos\n                from user_quest_counts u\n                join totals t on t.user_id = u.user_id\n                where u.group_id = ?\n            )\n            select t.user_id, t.total, b.quest_id,\n                   coalesce(nullif(b.quest_title, ''), q.title, ''), b.count,\n                   coalesce(q.image_url, '')\n            from totals t\n            join best b on b.user_id = t.user_id and b.pos = 1\n            left join rescue_quests q on q.quest_id = b.quest_id\n            order by t.total desc, t.reached, t.user_id\n            ", (group, top, group)).fetchall()
        return [Leader(*row) for row in rows]

def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else None
    print(json.dumps(get_counts(path), ensure_ascii=False, indent=2))
if __name__ == '__main__':
    main()

def code_recorded(db_path: str | None, code: str) -> bool:
    normalized = str(code).strip().upper()
    if not normalized:
        return False
    with transaction(db_path) as connection:
        row = connection.execute('select 1 from rescue_codes where code = ? limit 1', (normalized,)).fetchone()
    return row is not None
