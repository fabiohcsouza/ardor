"""Choosing the libraries that go in the package, on made-up files."""

from pathlib import Path

import pytest

from ardor.package import libraries, qt
from ardor.package.project import PackageError

CACHE = """2 libs found in cache `/etc/ld.so.cache'
\tlibnss3.so (libc6,x86-64) => /lib/x86_64-linux-gnu/libnss3.so
\tlibnss3.so (libc6) => /lib/i386-linux-gnu/libnss3.so
\tlibxcb-util.so.1 (libc6,x86-64, OS ABI: Linux 3.2.0) => /lib/x86_64-linux-gnu/libxcb-util.so.1
\tlibxcb-util.so.1 (libc6,x86-64) => /opt/old/libxcb-util.so.1
"""


def write(file: Path, text: str = "") -> Path:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, "utf-8")
    return file


def test_the_first_64_bit_library_of_a_name_is_the_one() -> None:
    assert libraries.system_libraries(CACHE) == {
        "libnss3.so": Path("/lib/x86_64-linux-gnu/libnss3.so"),
        "libxcb-util.so.1": Path("/lib/x86_64-linux-gnu/libxcb-util.so.1"),
    }


def test_closure_follows_what_is_copied_and_stops_at_the_host() -> None:
    root, cursor, util, dbus = (Path(name) for name in ("qxcb", "libxcb-cursor.so.0", "libxcb-util.so.1", "dbus"))
    needs = {
        root: ["libxcb-cursor.so.0", "libdbus-1.so.3", "libc.so.6"],
        cursor: ["libxcb-util.so.1"],
        util: ["libxcb-cursor.so.0"],  # a loop ends
        dbus: ["libsystemd.so.0"],
    }
    known = {"libxcb-cursor.so.0": cursor, "libxcb-util.so.1": util, "libdbus-1.so.3": dbus}
    assert libraries.closure([root], known, needs.__getitem__) == {root, cursor, util}


def test_every_missing_library_is_named_with_who_needs_it() -> None:
    needs = {Path("a"): ["libx.so.1", "liby.so.2"]}
    with pytest.raises(PackageError, match=r"libx\.so\.1 \(for a\), liby\.so\.2 \(for a\)"):
        libraries.closure([Path("a")], {}, needs.__getitem__)


@pytest.mark.parametrize("folder", [".", "nss"])
def test_nss_modules_are_beside_libnss3_or_in_its_folder(tmp_path: Path, folder: str) -> None:
    system = {"libnss3.so": tmp_path / "libnss3.so"}
    with pytest.raises(PackageError, match="libsoftokn3"):
        libraries.nss_modules(system)
    files = [write(tmp_path / folder / name) for name in libraries.NSS]
    assert libraries.nss_modules(system) == files


def test_the_newest_glibc_and_who_asks_for_it(tmp_path: Path) -> None:
    (tmp_path / "old.so").write_bytes(b"\x7fELF GLIBC_2.9\0GLIBC_2.34\0GLIBC_PRIVATE\0")
    (tmp_path / "new.so").write_bytes(b"\x7fELF GLIBC_2.4\0GLIBC_2.38\0")
    (tmp_path / "notes.txt").write_bytes(b"GLIBC_2.99")
    assert libraries.newest_glibc(tmp_path) == ((2, 38), "new.so")


def test_modules_that_the_app_names_are_found_and_qtpy_does_not_count(tmp_path: Path) -> None:
    for name in ("QtCore", "QtMultimedia", "QtCharts"):
        write(tmp_path / f"PySide6/{name}.abi3.so")
    write(tmp_path / "qtpy/QtCharts.py", "from PySide6.QtCharts import *")
    write(tmp_path / "app/sound.py", "from qtpy.QtMultimedia import QMediaPlayer\nfrom qtpy import QtCore, QtNothing")
    assert qt.other_modules(tmp_path) == ["QtMultimedia"]


def test_trim_keeps_what_is_used_the_code_and_the_data(tmp_path: Path) -> None:
    used = write(tmp_path / "Qt/lib/libQt6Core.so.6")
    kept = [
        write(tmp_path / name) for name in ("__init__.py", "Qt/resources/icudtl.dat", f"Qt/plugins/{qt.OPTIONAL[0]}")
    ]
    gone = [write(tmp_path / name) for name in ("designer", "QtCore.pyi", "Qt/lib/libQt6Quick3D.so.6")]
    qt.trim(tmp_path, {used})
    assert all(file.exists() for file in (used, *kept))
    assert not any(file.exists() for file in gone)
