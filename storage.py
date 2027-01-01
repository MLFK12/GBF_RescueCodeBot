from __future__ import annotations
import sqlite3
import threading
from contextlib import closing, contextmanager
from pathlib import Path
DEFAULT_DB = Path('data') / 'raid_rescue.sqlite3'
TIMEOUT = 5.0
_SCHEMA = (
    'CREATE TABLE IF NOT EXISTS rescue_card_deliveries (bot_id INTEGER NOT NULL, group_id INTEGER NOT NULL, code TEXT NOT NULL, PRIMARY KEY (bot_id, group_id, code)) WITHOUT ROWID',
    "CREATE TABLE IF NOT EXISTS rescue_codes (\n        code TEXT PRIMARY KEY NOT NULL,\n        group_id TEXT NOT NULL,\n        user_id TEXT NOT NULL,\n        quest_id TEXT NOT NULL,\n        quest_title TEXT NOT NULL DEFAULT '',\n        first_seen_at REAL NOT NULL\n    )", "CREATE TABLE IF NOT EXISTS user_quest_counts (\n        group_id TEXT NOT NULL,\n        user_id TEXT NOT NULL,\n        quest_id TEXT NOT NULL,\n        quest_title TEXT NOT NULL DEFAULT '',\n        count INTEGER NOT NULL CHECK (count > 0),\n        first_count_at REAL NOT NULL,\n        last_count_at REAL NOT NULL,\n        PRIMARY KEY (group_id, user_id, quest_id)\n    )", 'CREATE TABLE IF NOT EXISTS rescue_quests (\n        quest_id TEXT PRIMARY KEY NOT NULL,\n        title TEXT NOT NULL,\n        image_url TEXT NOT NULL\n    )', 'CREATE INDEX IF NOT EXISTS rescue_codes_group_time ON rescue_codes(group_id, first_seen_at)', 'CREATE INDEX IF NOT EXISTS rescue_codes_user ON rescue_codes(user_id)', 'CREATE INDEX IF NOT EXISTS rescue_counts_group_rank ON user_quest_counts(group_id, user_id, count DESC, last_count_at, quest_id)', 'CREATE INDEX IF NOT EXISTS rescue_counts_user ON user_quest_counts(user_id, group_id)')
_INIT_LOCK = threading.Lock()
_INITIALIZED: set[str] = set()

def _ensure_schema(db: sqlite3.Connection, target: Path) -> None:
    key = str(target)
    if key in _INITIALIZED:
        return
    with _INIT_LOCK:
        if key in _INITIALIZED:
            return
        db.execute('PRAGMA journal_mode=WAL')
        for statement in _SCHEMA:
            db.execute(statement)
        _INITIALIZED.add(key)

@contextmanager
def transaction(path=None, *, write: bool=False):
    target = (DEFAULT_DB if not path else Path(path)).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(target.as_uri(), uri=True, timeout=TIMEOUT, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        _ensure_schema(db, target)
        if not write:
            db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        with db:
            yield db
