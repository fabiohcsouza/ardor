"""What the site tests run in a process of their own: the date is fixed before the showcase loads there, and Qt wants
the main thread."""

import threading
import traceback
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from multiprocessing.queues import Queue
from pathlib import Path


def build_into(folder: str, slugs: list[str]) -> None:
    from tools.site.clock import freeze

    freeze()
    from tools.site import build
    from tools.site.record import showcase

    showcase()
    build.write_components(Path(folder), slugs, shoot=lambda *_: None)


def click_through(folder: str, queue: Queue) -> None:
    try:
        _click_through(Path(folder))
        queue.put(None)
    except Exception:
        queue.put(traceback.format_exc())


def _click_through(folder: Path) -> None:
    build_into(str(folder), ["button", "select"])
    from tools.site.shot import Camera

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    camera = Camera()
    try:
        _clicks(camera, f"http://127.0.0.1:{server.server_port}")
        _embedded(camera, folder, f"http://127.0.0.1:{server.server_port}")
    finally:
        server.shutdown()
    _pictures(folder)


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        """The test says what went wrong, not every request."""


def _shows(camera, code: str) -> None:
    assert camera.wait(10, lambda: camera.js(code)), f"{code}\npage: {camera.js('document.body.innerText')}"


def _clicks(camera, url: str) -> None:
    camera.open(f"{url}/previews/frame.html?actions.button_basic")
    _shows(camera, "document.body.innerText.includes('0 clicks')")
    for count in (1, 2):
        camera.js("document.querySelector('#root button').click()")
        _shows(camera, f"document.body.innerText.includes('{count} clicks')")
    _shows(camera, "document.getElementById('replay-note').hidden")

    camera.open(f"{url}/previews/frame.html?inputs.select_basic")
    camera.js("document.querySelector('#root [role=combobox], #root button').click()")
    camera.js("[...document.querySelectorAll('[role=option]')].find(o => o.innerText.includes('Canada')).click()")
    _shows(camera, "document.body.innerText.includes('Country: ca')")
    _shows(camera, "document.getElementById('replay-note').hidden")
    camera.js("for (const id of UI.els.keys()) UI.transport.event(id, 'change', 'nowhere')")
    _shows(camera, "!document.getElementById('replay-note').hidden")
    _shows(camera, "document.body.innerText.includes('uvx --from pyardor demo --page select')")


def _embedded(camera, folder: Path, url: str) -> None:
    """The page around the frame: it takes the height of the demo and passes the theme on."""
    from PySide6.QtCore import QUrl

    markup = (folder / "button.md").read_text(encoding="utf-8")
    page = markup[markup.index("<iframe") : markup.index("</script>") + len("</script>")]
    (folder / "page.html").write_text(f'<body data-md-color-scheme="default">{page}</body>', encoding="utf-8")
    camera.view.setUrl(QUrl(f"{url}/page.html"))
    _shows(camera, "document.querySelector('iframe')?.style.height.endsWith('px')")
    scheme = "getComputedStyle(document.querySelector('iframe').contentDocument.documentElement).colorScheme"
    _shows(camera, f"{scheme} === 'light'")
    camera.js("document.body.setAttribute('data-md-color-scheme', 'slate')")  # what the site's button does
    _shows(camera, f"{scheme} === 'dark'")
    camera.js("window.ardorPreviewTheme('light')")
    _shows(camera, f"{scheme} === 'light'")


def _pictures(folder: Path) -> None:
    """Two in a row: the second must not measure the page of the first."""
    from PySide6.QtGui import QImage

    from tools.site import build, shot

    build.write_components(
        folder.parent / "still", ["time-picker"], shoot=lambda shown, out: shot.shoot(shown[:2], out)
    )
    pictures = sorted((folder.parent / "still" / "previews" / "pictures").glob("*.png"))
    assert len(pictures) == 4
    for picture in pictures:
        image = QImage(str(picture))
        assert image.width() == shot.WIDTH * shot.SCALE
        assert image.height() < shot.HEIGHT_MAX * shot.SCALE / 2, f"{picture.name}: {image.height()} px"
        assert image.pixelColor(0, 0).alpha() == 0, f"{picture.name} has a background"
