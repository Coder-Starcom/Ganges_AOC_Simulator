"""Capture dashboard screenshots from a running server using Chrome DevTools.

Usage (with the API serving ``frontend/dist`` on port 8010):

    .venv/Scripts/python.exe scripts/capture_screenshots.py

Requires Chrome and the ``websockets`` package. Chrome's headless screenshot
flag does not reliably exit on WebGL pages, so this drives one headless browser
over CDP and closes it explicitly.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

import websockets

CHROME = Path(
    os.environ.get(
        "CHROME_PATH", r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    )
)
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "screenshots"
BASE_URL = os.environ.get("DASHBOARD_URL", "http://127.0.0.1:8010")
PORT = 9333
ROUTES = {
    "overview": "Operations overview",
    "operations": "Airport operations",
    "scenarios": "Scenarios and simulation runs",
    "experiments": "Committed experiment artefacts",
    "optimisation": "Operational optimisation",
    "results": "Results and comparisons",
    "documentation": "Research documentation",
}


def _wait_for_debugger(timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{PORT}/json/version", timeout=1
            ) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(0.3)
    raise RuntimeError("Chrome DevTools endpoint did not start")


def _new_target(url: str) -> str:
    encoded = urllib.parse.quote(url, safe="")
    request = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/json/new?{encoded}", method="PUT"
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        payload = json.load(response)
    return payload["webSocketDebuggerUrl"]


class CDP:
    def __init__(self, socket) -> None:
        self.socket = socket
        self.counter = 0

    async def command(self, method: str, params: dict | None = None) -> dict:
        self.counter += 1
        message_id = self.counter
        await self.socket.send(
            json.dumps({"id": message_id, "method": method, "params": params or {}})
        )
        while True:
            raw = await asyncio.wait_for(self.socket.recv(), timeout=30)
            message = json.loads(raw)
            if message.get("id") == message_id:
                if "error" in message:
                    raise RuntimeError(message["error"])
                return message.get("result", {})

    async def evaluate(self, expression: str):
        result = await self.command(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True},
        )
        return result.get("result", {}).get("value")


async def _capture(cdp: CDP, route: str, marker: str) -> None:
    url = f"{BASE_URL}/?shot={route}#/{route}"
    await cdp.command(
        "Emulation.setDeviceMetricsOverride",
        {"width": 1600, "height": 1000, "deviceScaleFactor": 1, "mobile": False},
    )
    await cdp.command("Page.navigate", {"url": url})
    needs_canvas = route in {"overview", "operations"}
    deadline = time.time() + 45
    while time.time() < deadline:
        await asyncio.sleep(0.6)
        text = await cdp.evaluate("document.body ? document.body.innerText : ''")
        has_canvas = await cdp.evaluate(
            "!!document.querySelector('.twin-viewport canvas')"
        )
        if (
            text
            and marker.lower() in (text or "").lower()
            and "Loading" not in text
            and "Starting 3D renderer" not in text
            and (has_canvas or not needs_canvas)
        ):
            break
    await asyncio.sleep(2.5)
    shot = await cdp.command(
        "Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False}
    )
    OUTPUT.mkdir(parents=True, exist_ok=True)
    path = OUTPUT / f"{route}.png"
    path.write_bytes(base64.b64decode(shot["data"]))
    print(f"{route}: {path.stat().st_size} bytes")


async def main() -> None:
    if not CHROME.is_file():
        raise SystemExit("Chrome not found")
    profile = Path(tempfile.mkdtemp(prefix="ganges-cdp-"))
    process = subprocess.Popen(
        [
            str(CHROME),
            "--headless=new",
            "--disable-gpu",
            "--enable-unsafe-swiftshader",
            "--use-angle=swiftshader",
            "--hide-scrollbars",
            "--window-size=1600,1000",
            f"--remote-debugging-port={PORT}",
            f"--user-data-dir={profile}",
            "--no-first-run",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_debugger()
        socket_url = _new_target(f"{BASE_URL}/#/overview")
        async with websockets.connect(socket_url, max_size=64 * 1024 * 1024) as socket:
            cdp = CDP(socket)
            await cdp.command("Page.enable")
            await cdp.command("Runtime.enable")
            for route, marker in ROUTES.items():
                await _capture(cdp, route, marker)
    finally:
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
