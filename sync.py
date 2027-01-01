from __future__ import annotations
import hashlib
import json
import logging
import shutil
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import httpx
logger = logging.getLogger(__name__)
MANIFEST_PATH = '/api/rescue/manifest'
SHARED_PATH = '/api/rescue/shared'
QUEST_PATH = '/api/rescue/quests/{quest_id}'
IMAGE_PATH = '/api/rescue/images/{quest_id}'

class SyncError(Exception):
    pass

def _read_key(key: str, key_file: str) -> str:
    if key_file:
        try:
            return Path(key_file).read_text(encoding='utf-8-sig').strip()
        except OSError as exc:
            raise SyncError(f'读取资料服务密钥文件失败 ({type(exc).__name__})') from None
    return key.strip()

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def _local_manifest(data_dir: Path) -> dict:
    try:
        data = json.loads((data_dir / 'manifest.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}

def has_catalog(data_dir: Path | str) -> bool:
    root = Path(data_dir)
    return (root / 'manifest.json').is_file() and (root / 'shared.json').is_file() and (root / 'quests').is_dir()

def _with_retry(attempts: int, delay: float, request):
    last: Exception | None = None
    for attempt in range(max(1, attempts)):
        try:
            return request()
        except httpx.TransportError as exc:
            last = exc
            if attempt + 1 >= max(1, attempts):
                break
            time.sleep(max(0.0, delay))
    raise SyncError(f'资料服务请求失败 ({type(last).__name__})') from last

def _fetch_bytes(client: httpx.Client, url: str, headers: dict[str, str], *, attempts: int, retry_delay: float) -> bytes:

    def go() -> bytes:
        response = client.get(url, headers=headers)
        if response.status_code == 404:
            raise SyncError(f'资料不存在 ({url})')
        response.raise_for_status()
        return response.content
    return _with_retry(attempts, retry_delay, go)

def _fetch_json(client: httpx.Client, url: str, headers: dict[str, str], *, attempts: int, retry_delay: float) -> dict:
    payload = json.loads(_fetch_bytes(client, url, headers, attempts=attempts, retry_delay=retry_delay))
    if not isinstance(payload, dict):
        raise SyncError('资料服务响应无效')
    return payload

def _fetch_atom(client: httpx.Client, base: str, headers: dict[str, str], qid: str, meta: dict, existing_images: Path, *, force: bool, attempts: int, retry_delay: float) -> tuple[str, bytes, bytes | None]:
    atom = _fetch_bytes(client, base + QUEST_PATH.format(quest_id=qid), headers, attempts=attempts, retry_delay=retry_delay)
    if _sha256(atom) != str(meta.get('sha256') or ''):
        raise SyncError(f'副本资料校验失败 ({qid})')
    image: bytes | None = None
    expected = meta.get('image_sha256')
    if expected:
        cached = existing_images / f'{qid}.png'
        if not force and cached.is_file():
            data = cached.read_bytes()
            if _sha256(data) == expected:
                image = data
        if image is None:
            image = _fetch_bytes(client, base + IMAGE_PATH.format(quest_id=qid), headers, attempts=attempts, retry_delay=retry_delay)
            if _sha256(image) != expected:
                raise SyncError(f'缩略图校验失败 ({qid})')
    return (qid, atom, image)

def _swap(temp: Path, data_dir: Path) -> None:
    backup = data_dir.with_name(data_dir.name + '.old')
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
    if data_dir.exists():
        data_dir.rename(backup)
    temp.rename(data_dir)
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)

def ensure_pack(data_dir: Path | str, *, server: str, key: str='', key_file: str='', timeout: float=30.0, attempts: int=3, retry_delay: float=1.5, force: bool=False, concurrency: int=8) -> bool:
    data_dir = Path(data_dir)
    if not force and has_catalog(data_dir):
        return True
    base = (server or '').strip().rstrip('/')
    if not base:
        raise SyncError('未配置 RAID_RESCUE_DATA_SERVER')
    headers: dict[str, str] = {}
    token = _read_key(key, key_file)
    if token:
        headers['Authorization'] = f'Bearer {token}'
    data_dir.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=timeout, trust_env=False) as client:
        manifest = _fetch_json(client, base + MANIFEST_PATH, headers, attempts=attempts, retry_delay=retry_delay)
        quests = manifest.get('quests') or {}
        if not isinstance(quests, dict) or not quests:
            raise SyncError('manifest 缺少 quests')
        local = _local_manifest(data_dir)
        if not force and has_catalog(data_dir) and (local.get('version') == manifest.get('version')):
            return True
        shared = _fetch_bytes(client, base + SHARED_PATH, headers, attempts=attempts, retry_delay=retry_delay)
        workers = max(1, int(concurrency))
        results: list[tuple[str, bytes, bytes | None]] = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_fetch_atom, client, base, headers, str(qid), meta if isinstance(meta, dict) else {}, data_dir / 'images' / 'quests', force=force, attempts=attempts, retry_delay=retry_delay) for qid, meta in sorted(quests.items())]
            for future in futures:
                results.append(future.result())
        temp = Path(tempfile.mkdtemp(prefix=f'{data_dir.name}-', dir=str(data_dir.parent)))
        try:
            (temp / 'quests').mkdir(parents=True)
            (temp / 'images' / 'quests').mkdir(parents=True)
            (temp / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
            (temp / 'shared.json').write_bytes(shared)
            for qid, atom, image in results:
                (temp / 'quests' / f'{qid}.json').write_bytes(atom)
                if image is not None:
                    (temp / 'images' / 'quests' / f'{qid}.png').write_bytes(image)
            _swap(temp, data_dir)
        except Exception:
            shutil.rmtree(temp, ignore_errors=True)
            raise
        logger.info('救援资料已更新 quests=%s images=%s', len(quests), manifest.get('counts', {}).get('images'))
    return True
