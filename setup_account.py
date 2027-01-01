from __future__ import annotations
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from websockets.sync.client import connect
BROWSER_CANDIDATES = ('C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', 'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe', 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', 'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe', 'C:\\Program Files\\Chromium\\Application\\chrome.exe', '/usr/bin/microsoft-edge', '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge')
BROWSER_NAMES = ('msedge', 'chrome', 'chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable', 'microsoft-edge')

def _browser_path() -> str:
    for name in BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    for candidate in BROWSER_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    raise RuntimeError('请安装 Edge、Chrome 或 Chromium 用于手动登录')
GAME_URL = 'https://game.granbluefantasy.jp/'
LOGIN_TIMEOUT = 600.0
POLL_SECONDS = 1.0
HTTP_TIMEOUT = 3.0
TERMINATE_TIMEOUT = 5.0
COOKIE_DOMAIN = 'granbluefantasy.jp'
COOKIE_DEFAULT = 'data/raid_rescue_cookie.txt'
VERSION_PATTERN = re.compile('"version"\\s*:\\s*"([0-9]{1,20})"')
USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36'

def _read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except OSError:
        return values
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('#') or '=' not in stripped:
            continue
        key, value = stripped.split('=', 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values

def _setting(env: dict[str, str], key: str, default: str='') -> str:
    value = os.environ.get(key)
    if value:
        return value
    return env.get(key, default)

def _write_env(path: Path, updates: dict[str, str]) -> None:
    lines: list[str] = []
    if path.is_file():
        lines = path.read_text(encoding='utf-8').splitlines()
    remaining = dict(updates)
    output: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and (not stripped.startswith('#')) and ('=' in stripped):
            key = stripped.split('=', 1)[0].strip()
            if key in remaining:
                output.append(f'{key}={remaining.pop(key)}')
                continue
        output.append(line)
    for key, value in remaining.items():
        output.append(f'{key}={value}')
    path.write_text('\n'.join(output).rstrip() + '\n', encoding='utf-8')

def _open(url: str):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(url, timeout=HTTP_TIMEOUT)

def _available_port() -> int:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return int(sock.getsockname()[1])

def _find_target(port: int) -> dict | None:
    try:
        with _open(f'http://127.0.0.1:{port}/json') as response:
            targets = json.loads(response.read().decode('utf-8'))
    except Exception:
        return None
    for target in targets:
        if target.get('type') == 'page' and str(target.get('url') or '').startswith(GAME_URL):
            return target
    return None

class _Cdp:

    def __init__(self, url: str) -> None:
        self.ws = connect(url, max_size=64 * 1024 * 1024)
        self.serial = 0

    def call(self, method: str, params: dict | None=None) -> dict:
        self.serial += 1
        request_id = self.serial
        self.ws.send(json.dumps({'id': request_id, 'method': method, 'params': params or {}}))
        while True:
            message = json.loads(self.ws.recv())
            if message.get('id') == request_id:
                if message.get('error'):
                    raise RuntimeError(f'CDP {method} 失败')
                return message.get('result', {})

    def evaluate(self, expression: str):
        response = self.call('Runtime.evaluate', {'expression': expression, 'returnByValue': True, 'awaitPromise': True})
        return response.get('result', {}).get('result', {}).get('value')

    def cookies(self) -> list[dict]:
        return self.call('Network.getAllCookies', {}).get('cookies', [])

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass

def _fetch_version(cookie_header: str) -> str:
    request = urllib.request.Request(GAME_URL, headers={'Cookie': cookie_header, 'User-Agent': USER_AGENT})
    try:
        with _open(request) as response:
            html = response.read().decode('utf-8', 'replace')
    except Exception:
        return ''
    match = VERSION_PATTERN.search(html)
    return match.group(1) if match else ''

def main() -> int:
    root = Path.cwd()
    env_file = _setting(_read_env(root / '.env'), 'RAID_RESCUE_ENV_FILE').strip()
    env_path = Path(env_file) if env_file else root / '.env'
    env = _read_env(env_path)
    cookie_setting = _setting(env, 'RAID_RESCUE_COOKIE_FILE', COOKIE_DEFAULT).strip() or COOKIE_DEFAULT
    cookie_path = Path(cookie_setting)
    if not cookie_path.is_absolute():
        cookie_path = root / cookie_path
    try:
        executable = _browser_path()
    except RuntimeError as exc:
        print(str(exc))
        return 1
    port = _available_port()
    profile = tempfile.mkdtemp(prefix='raid_rescue_login_')
    process = subprocess.Popen([executable, f'--remote-debugging-port={port}', f'--user-data-dir={profile}', '--no-first-run', '--no-default-browser-check', '--new-window', GAME_URL], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cdp: _Cdp | None = None
    try:
        print('请在浏览器窗口登录游戏账号')
        deadline = time.monotonic() + LOGIN_TIMEOUT
        uid = ''
        while time.monotonic() < deadline:
            if cdp is None:
                target = _find_target(port)
                if target is not None:
                    try:
                        cdp = _Cdp(str(target['webSocketDebuggerUrl']))
                    except Exception:
                        cdp = None
            else:
                try:
                    uid = str(cdp.evaluate("String(window.Game && Game.userId || '')") or '').strip()
                except Exception:
                    cdp.close()
                    cdp = None
            if uid:
                break
            time.sleep(POLL_SECONDS)
        if not uid:
            print('登录超时，未检测到游戏用户 ID')
            return 1
        cookies = [c for c in cdp.cookies() if COOKIE_DOMAIN in str(c.get('domain') or '')]
        header = '; '.join((f"{c.get('name')}={c.get('value')}" for c in cookies if c.get('name')))
        if not header:
            print('未获取到游戏 Cookie')
            return 1
        cookie_path.parent.mkdir(parents=True, exist_ok=True)
        cookie_path.write_text(header, encoding='utf-8')
        version = _fetch_version(header)
        updates = {'RAID_RESCUE_UID': uid, 'RAID_RESCUE_COOKIE_FILE': cookie_setting}
        if version:
            updates['RAID_RESCUE_VERSION'] = version
        env_path.parent.mkdir(parents=True, exist_ok=True)
        _write_env(env_path, updates)
        print(f'Cookie 已写入 {cookie_path}')
        print(f'UID {uid}')
        if version:
            print(f'版本 {version}')
        print('配置已写入项目 .env，重启 NoneBot 生效')
        return 0
    finally:
        if cdp is not None:
            cdp.close()
        try:
            process.terminate()
            process.wait(timeout=TERMINATE_TIMEOUT)
        except Exception:
            try:
                process.kill()
            except Exception:
                pass
        shutil.rmtree(profile, ignore_errors=True)
if __name__ == '__main__':
    raise SystemExit(main())
