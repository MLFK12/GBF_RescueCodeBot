from __future__ import annotations
import json
import threading
from pathlib import Path
from typing import Any

class Catalog:

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self._lock = threading.Lock()
        self._images: dict[str, bytes] = {}
        self.boss_pages: dict[str, Any] = {}
        self.dungeon_pages: dict[str, Any] = {}
        self.raid_battles: dict[str, Any] = {}
        self.primarch_redirects: set[str] = set()
        self.summons: list[dict] = []
        self.images: dict[str, str] = {}
        self.version = ''
        self._loaded = False
        self._load()

    def _load(self) -> None:
        try:
            manifest = json.loads((self.root / 'manifest.json').read_text(encoding='utf-8'))
            shared = json.loads((self.root / 'shared.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return
        if not isinstance(manifest, dict) or not isinstance(shared, dict):
            return
        self.version = str(manifest.get('version') or '')
        self.dungeon_pages = shared.get('dungeon_pages') or {}
        self.primarch_redirects = set(shared.get('primarch_redirects') or [])
        self.summons = list(shared.get('summons') or [])
        quests = manifest.get('quests') or {}
        for qid in quests:
            try:
                atom = json.loads((self.root / 'quests' / f'{qid}.json').read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not isinstance(atom, dict):
                continue
            page = atom.get('boss_page')
            if page:
                self.boss_pages[str(qid)] = page
            battle = atom.get('raid_battle')
            if battle:
                self.raid_battles[str(qid)] = battle
            if (quests.get(qid) or {}).get('image_sha256'):
                self.images[str(qid)] = f'images/quests/{qid}.png'
        self._loaded = True

    @property
    def loaded(self) -> bool:
        return self._loaded

    def boss_page(self, quest_id: str) -> dict | None:
        return self.boss_pages.get(quest_id)

    def dungeon_page(self, name: str) -> dict | None:
        return self.dungeon_pages.get(name)

    def raid_battle(self, quest_id: str) -> dict | None:
        return self.raid_battles.get(quest_id)

    def primarch_redirect(self, name_en: str) -> bool:
        return name_en in self.primarch_redirects

    def summon_names(self) -> list[dict]:
        return self.summons

    def image(self, quest_id: str) -> bytes | None:
        with self._lock:
            cached = self._images.get(quest_id)
        if cached is not None:
            return cached
        relative = self.images.get(quest_id)
        if not relative:
            return None
        try:
            data = (self.root / relative).read_bytes()
        except OSError:
            return None
        with self._lock:
            self._images[quest_id] = data
        return data
