"""The part of PySide6 that a window of ardor uses. The rest (Designer, QML, 3D, charts...) is most of its files."""

from __future__ import annotations

import re
from pathlib import Path

# the bindings that pywebview, qtpy and ardor import
MODULES = (
    "QtCore",
    "QtDBus",
    "QtGui",
    "QtNetwork",
    "QtOpenGL",
    "QtPrintSupport",
    "QtSvg",
    "QtWebChannel",
    "QtWebEngineCore",
    "QtWebEngineWidgets",
    "QtWidgets",
)
PLUGINS = (
    "platforms/libqxcb.so",
    "platforms/libqwayland*.so",
    "platforms/libqoffscreen.so",
    "platforminputcontexts/libcompose*.so",
    "platforminputcontexts/libibus*.so",
    "platformthemes/libqxdg*.so",
    "xcbglintegrations/*.so",
    "wayland-decoration-client/*.so",
    "wayland-graphics-integration-client/*.so",
    "wayland-shell-integration/*.so",
    "iconengines/*.so",
    "imageformats/libq[!p]*.so",  # not libqpdf, which needs the PDF module
    "tls/*.so",
)
# these load only on a system that has GTK or CUPS, whose libraries stay there
OPTIONAL = ("platformthemes/libqgtk3.so", "printsupport/libcupsprintersupport.so")
DATA = ("Qt/resources", "Qt/translations")
_BINDING = re.compile(r"\bQt\w+")


def other_modules(site: Path) -> list[str]:
    """The Qt modules, besides `MODULES`, that the Python code of the app and of its packages names."""
    bindings = {file.name.partition(".")[0] for file in (site / "PySide6").glob("Qt*.abi3.so")}
    named: set[str] = set()
    for file in site.rglob("*.py"):
        if file.relative_to(site).parts[0] not in ("PySide6", "shiboken6", "qtpy"):
            named.update(_BINDING.findall(file.read_text("utf-8", errors="replace")))
    return sorted(named & bindings - set(MODULES))


def roots(pyside: Path, modules: list[str]) -> list[Path]:
    """The files that Python and Qt open by themselves; every other library is loaded by one of them."""
    files = [pyside / f"{name}.abi3.so" for name in (*MODULES, *modules)]
    plugins = [file for pattern in PLUGINS for file in (pyside / "Qt/plugins").glob(pattern)]
    return [*files, pyside / "Qt/libexec/QtWebEngineProcess", *plugins]


def bundled(site: Path) -> dict[str, Path]:
    """name: file of the libraries that the wheels of Qt bring."""
    folders = (site / "PySide6/Qt/lib", site / "PySide6", site / "shiboken6")
    return {file.name: file for folder in folders for file in folder.glob("lib*.so*")}


def trim(pyside: Path, used: set[Path]) -> None:
    """Delete the files of PySide6 that are not in `used`, but its Python code and its data."""
    keep = used | {pyside / "Qt/plugins" / plugin for plugin in OPTIONAL}
    data = tuple(pyside / folder for folder in DATA)
    for file in pyside.rglob("*"):
        if file.is_dir() or file in keep or file.suffix in (".py", ".pyc"):
            continue
        if not any(file.is_relative_to(folder) for folder in data):
            file.unlink()
