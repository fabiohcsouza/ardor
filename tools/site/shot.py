"""Pictures of the demos that stay pictures: 2x, light and dark, from a page that is never on screen."""

from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from ardor.showcase.components.demo import stage
from ardor.transport.native import headless_env
from ardor.transport.web import WebTransport, serving

from .clock import date_js
from .preview import Shown
from .record import showcase

WIDTH = 760  # px of a page's text column
HEIGHT_MAX = 1400
SCALE = 2
WAIT_S = 15
SETTLE_S = 0.2
LIB_S = 1.0  # a lib (a map, an editor) draws some time after the page mounts
FLIP_S = 0.15
STILL = """
document.head.append(Object.assign(document.createElement("style"), { textContent:
  "html, body, #root { height: auto !important; background: transparent !important } " +
  "*, *::before, *::after { animation: none !important; " +
  "transition: none !important; caret-color: transparent !important } " +
  ".leaflet-tile-loaded { opacity: 1 !important }" }));
document.activeElement?.blur();
"""


class Camera:
    """One hidden browser page for all the pictures."""

    def __init__(self) -> None:
        headless_env()
        os.environ["QT_SCALE_FACTOR"] = str(SCALE)
        from PySide6.QtCore import Qt
        from PySide6.QtWebEngineCore import QWebEngineScript
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWidgets import QApplication

        self.app = QApplication.instance() or QApplication([])
        self.view = QWebEngineView()
        self.view.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.view.page().setBackgroundColor(Qt.GlobalColor.transparent)
        script = QWebEngineScript()
        script.setSourceCode(date_js())
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        self.view.page().scripts().insert(script)
        self.view.resize(WIDTH, HEIGHT_MAX)
        self.view.show()  # on Qt's offscreen platform

    def wait(self, seconds: float, until: Callable[[], Any] = lambda: False) -> Any:
        end = time.monotonic() + seconds
        while not (found := until()) and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        return found

    def js(self, code: str) -> Any:
        answer: list[Any] = []
        self.view.page().runJavaScript(code, answer.append)
        self.wait(WAIT_S, lambda: answer)
        return answer[0] if answer else None

    def open(self, url: str) -> None:
        from PySide6.QtCore import QUrl

        self.view.resize(WIDTH, HEIGHT_MAX)
        self.view.setUrl(QUrl(url))
        # the page before this one answers until the new one takes its place
        mounted = f"location.href.startsWith({json.dumps(url)}) && document.querySelectorAll('#root [data-id]').length"
        if not self.wait(WAIT_S, lambda: self.js(mounted)):
            raise TimeoutError("the demo did not mount")

    def settle(self, old: Any = None) -> Any:
        """What it sees once two looks in a row are the same (a graph finds its place) and no longer `old`."""
        looks: list[Any] = [old]

        def same() -> bool:
            self.wait(FLIP_S)
            looks.append(self.view.grab().toImage())
            return looks[-1] == looks.pop(0) != old

        self.wait(WAIT_S, same)
        return looks[-1]


def shoot(shown: Iterable[Shown], out: Path) -> None:
    todo = [one for one in shown if not one.live]
    if not todo:
        return
    out.mkdir(parents=True, exist_ok=True)
    camera = Camera()
    for one in todo:
        app = showcase()
        app.view = lambda state, demo=one.demo: stage(demo, state)
        app.start = one.slug
        with serving(app, WebTransport) as (_session, _transport, server, url):
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
            try:
                _photograph(camera, url, out / one.demo.id)
            finally:
                camera.view.setUrl("about:blank")
                server.shutdown()


def _photograph(camera: Camera, url: str, target: Path) -> None:
    camera.open(url)
    camera.js(STILL + "UI.setTheme('light')")
    camera.wait(LIB_S if camera.js("!!document.querySelector('[src*=vendor], [href*=vendor]')") else SETTLE_S)
    camera.settle()
    height = camera.js("Math.ceil(document.body.getBoundingClientRect().height)")
    camera.view.resize(WIDTH, min(height, HEIGHT_MAX))
    light = camera.settle()
    camera.js("UI.setTheme('dark')")
    dark = camera.settle(light)
    if dark == light:
        raise TimeoutError(f"{target.name} did not turn dark")
    for theme, look in (("light", light), ("dark", dark)):
        if not look.save(str(target.with_name(f"{target.name}-{theme}.png"))):
            raise OSError(f"no picture for {target.name}")
