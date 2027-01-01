from __future__ import annotations
import atexit
import base64
import json
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from websockets.sync.client import connect
BROWSER_CANDIDATES = ('C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', 'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe', 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', 'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe', 'C:\\Program Files\\Chromium\\Application\\chrome.exe', '/usr/bin/microsoft-edge', '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge')
BROWSER_NAMES = ('msedge', 'chrome', 'chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable', 'microsoft-edge')
_lock = threading.RLock()
_browser: 'Browser | None' = None
TARGET_TIMEOUT = 20.0
TARGET_POLL_SECONDS = 0.2
DEBUGGER_HTTP_TIMEOUT = 1.0
WEBSOCKET_MAX_SIZE = 64 * 1024 * 1024
WINDOW_SIZE = '1400,2200'
TERMINATE_TIMEOUT = 5.0
DOCUMENT_TIMEOUT = 15.0
DOCUMENT_SETTLE_SECONDS = 0.2
READY_POLL_SECONDS = 0.03
IMAGE_WAIT_TIMEOUT = 10.0
IMAGE_POLL_SECONDS = 0.05
_custom_browser: str | None = None

def set_browser_path(path: str | None) -> None:
    global _custom_browser
    _custom_browser = (path or '').strip() or None

def _browser_path() -> str:
    if _custom_browser and Path(_custom_browser).is_file():
        return _custom_browser
    for name in BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    for candidate in BROWSER_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    raise RuntimeError('未找到可用浏览器（Edge/Chrome/Chromium），请设置 RAID_RESCUE_BROWSER_PATH')

def _available_port() -> int:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return int(sock.getsockname()[1])

class Browser:

    def __init__(self) -> None:
        self._profile: str | None = None
        self._process: subprocess.Popen | None = None
        self._ws = None
        self._port = 0
        self._counter = 0
        self._viewport: tuple[int, int, float] | None = None
        self._document_base: str | None = None

    def _start(self) -> None:
        executable = _browser_path()
        self._port = _available_port()
        self._profile = tempfile.mkdtemp(prefix='headless_browser_')
        self._process = subprocess.Popen([executable, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-background-networking', '--remote-allow-origins=*', f'--remote-debugging-port={self._port}', f'--user-data-dir={self._profile}', f'--window-size={WINDOW_SIZE}', 'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        target = self._wait_target()
        self._ws = connect(target['webSocketDebuggerUrl'], max_size=WEBSOCKET_MAX_SIZE)
        self.call('Page.enable')
        self.call('Runtime.enable')
        self._viewport = None
        self._document_base = None

    def _wait_target(self, timeout: float=TARGET_TIMEOUT) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{self._port}/json', timeout=DEBUGGER_HTTP_TIMEOUT) as response:
                    targets = json.loads(response.read().decode('utf-8'))
                for target in targets:
                    if target.get('type') == 'page' and target.get('webSocketDebuggerUrl'):
                        return target
            except Exception:
                pass
            time.sleep(TARGET_POLL_SECONDS)
        raise RuntimeError('浏览器调试端口未就绪')

    def _alive(self) -> bool:
        return self._process is not None and self._process.poll() is None and (self._ws is not None)

    def _ensure(self) -> None:
        if not self._alive():
            self._close_quietly()
            self._start()

    def _close_quietly(self) -> None:
        try:
            if self._ws is not None:
                self._ws.close()
        except Exception:
            pass
        self._ws = None
        self._viewport = None
        self._document_base = None
        try:
            if self._process is not None and self._process.poll() is None:
                self._process.terminate()
                try:
                    self._process.wait(timeout=TERMINATE_TIMEOUT)
                except subprocess.TimeoutExpired:
                    self._process.kill()
        except Exception:
            pass
        self._process = None
        if self._profile:
            shutil.rmtree(self._profile, ignore_errors=True)
            self._profile = None

    def close(self) -> None:
        with _lock:
            self._close_quietly()

    def call(self, method: str, params: dict[str, Any] | None=None) -> dict[str, Any]:
        self._counter += 1
        request_id = self._counter
        try:
            self._ws.send(json.dumps({'id': request_id, 'method': method, 'params': params or {}}))
            while True:
                message = json.loads(self._ws.recv())
                if message.get('id') == request_id:
                    if message.get('error'):
                        raise RuntimeError(f"CDP {method} 失败: {message['error']}")
                    return message
        except Exception:
            self._close_quietly()
            raise

    def evaluate(self, expression: str) -> Any:
        response = self.call('Runtime.evaluate', {'expression': expression, 'returnByValue': True, 'awaitPromise': True})
        return response.get('result', {}).get('result', {}).get('value')

    def goto(self, url: str, *, width: int, height: int, scale: float=1.0) -> None:
        self._ensure()
        self.set_viewport(width=width, height=height, scale=scale)
        self.call('Page.navigate', {'url': url})
        self._document_base = None

    def set_viewport(self, *, width: int, height: int, scale: float=1.0) -> None:
        self._ensure()
        key = (int(width), int(height), float(scale))
        if self._viewport == key:
            return
        self.call('Emulation.setDeviceMetricsOverride', {'width': key[0], 'height': key[1], 'deviceScaleFactor': key[2], 'mobile': False})
        self._viewport = key

    def use_document_base(self, url: str) -> None:
        self._ensure()
        if self._document_base == url:
            return
        self.call('Page.navigate', {'url': url})
        self._document_base = url
        self.wait_document(timeout=DOCUMENT_TIMEOUT, settle=0.0)

    def write_html(self, html: str) -> None:
        self._ensure()
        self.evaluate('document.open();document.write(%s);document.close();' % json.dumps(html))

    def wait_document(self, timeout: float=DOCUMENT_TIMEOUT, settle: float=DOCUMENT_SETTLE_SECONDS) -> None:
        try:
            self.call('Runtime.evaluate', {'expression': "new Promise(r => { if (document.readyState === 'complete') r(null); else window.addEventListener('load', () => r(null), {once: true}); })", 'awaitPromise': True, 'returnByValue': True, 'timeout': int(timeout * 1000)})
            if settle:
                time.sleep(settle)
            return
        except Exception:
            pass
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                state = self.evaluate('document.readyState')
            except Exception:
                state = None
            if state == 'complete':
                break
            time.sleep(READY_POLL_SECONDS)
        time.sleep(settle)

    def wait_images(self, timeout: float=IMAGE_WAIT_TIMEOUT) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                pending = int(self.evaluate('Array.from(document.images).filter(i => !i.complete || !i.naturalWidth).length') or 0)
            except Exception:
                pending = 0
            if pending <= 0:
                return
            time.sleep(IMAGE_POLL_SECONDS)

    def screenshot(self, clip: dict | None=None, *, beyond: bool=False) -> bytes:
        params: dict[str, Any] = {'format': 'png'}
        if clip is not None:
            params['clip'] = clip
            if beyond:
                params['captureBeyondViewport'] = True
        response = self.call('Page.captureScreenshot', params)
        payload = response.get('result', {}).get('data')
        if not payload:
            raise RuntimeError('浏览器截图失败')
        return base64.b64decode(payload)

def _get_browser() -> Browser:
    global _browser
    if _browser is None:
        _browser = Browser()
        atexit.register(_browser.close)
    return _browser

@contextmanager
def browser_session():
    with _lock:
        browser = _get_browser()
        browser._ensure()
        try:
            yield browser
        except Exception:
            try:
                browser._close_quietly()
            except Exception:
                pass
            raise
