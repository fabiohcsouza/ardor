"""Which shared libraries go in the package, and the glibc that the result asks for."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from .project import PackageError

# Taken from the user's system, never copied: a copy would not match what loads it or what it talks to.
# From https://github.com/AppImage/pkg2appimage/blob/master/excludelist, plus what Mesa's driver loads.
_HOST = """
ld-linux-x86-64 libc libdl libm libpthread libresolv librt libutil                       # glibc
libgcc_s libstdc++                                                                       # the driver needs its own
libEGL libGL libGLX libGLdispatch libOpenGL libdrm libgbm libvulkan                      # the video driver
libwayland-client libwayland-server libexpat libz libzstd                                # what Mesa loads
libX11 libX11-xcb libXau libXdmcp libXext libXxf86vm libxcb libxshmfence
libxcb-dri2 libxcb-dri3 libxcb-glx libxcb-present libxcb-randr libxcb-shm libxcb-sync libxcb-xfixes
libasound libpulse libpipewire-0.3                                                       # sound
libfontconfig libfreetype libharfbuzz                                                    # fonts
libdbus-1 libglib-2.0 libgio-2.0 libgobject-2.0 libgmodule-2.0 libgthread-2.0 libudev    # the base of a desktop
libgssapi_krb5 libkrb5 libk5crypto libcom_err libuuid libICE libSM
"""
HOST = frozenset(name for line in _HOST.splitlines() for name in line.partition("#")[0].split())
NSS = ("libsoftokn3.so", "libfreebl3.so", "libfreeblpriv3.so", "libnssckbi.so")  # libnss3 opens them by itself
_CACHE_LINE = re.compile(r"^\s*(\S+) \(.*x86-64.*\) => (\S+)$", re.MULTILINE)
_GLIBC = re.compile(rb"\bGLIBC_(\d+)\.(\d+)")


def system_libraries(cache: str) -> dict[str, Path]:
    """name: file of the 64-bit libraries in the text of `ldconfig -p`; the first one of a name is the one loaded."""
    found: dict[str, Path] = {}
    for name, file in _CACHE_LINE.findall(cache):
        found.setdefault(name, Path(file))
    return found


def nss_modules(system: Mapping[str, Path]) -> list[Path]:
    """The files of `NSS`: beside libnss3, or in a folder `nss` there (Debian and Ubuntu)."""
    if "libnss3.so" not in system:
        return []  # `closure` says that it is missing
    folder = system["libnss3.so"].parent
    found = [next((f for f in (folder / name, folder / "nss" / name) if f.is_file()), folder / name) for name in NSS]
    if missing := [file.name for file in found if not file.is_file()]:
        raise PackageError(f"NSS is not whole on this system, missing: {', '.join(missing)}")
    return found


def closure(roots: Iterable[Path], known: Mapping[str, Path], needed: Callable[[Path], list[str]]) -> set[Path]:
    """`roots` and every library they load, directly or not, but those of the `HOST`. `known` finds a library by name
    and `needed` lists the names that a file asks for."""
    seen: set[Path] = set()
    missing: dict[str, str] = {}
    todo = list(roots)
    while todo:
        file = todo.pop()
        if file in seen:
            continue
        seen.add(file)
        for name in needed(file):
            if name.partition(".so")[0] in HOST:
                continue
            if name in known:
                todo.append(known[name])
            else:
                missing.setdefault(name, file.name)
    if missing:
        listed = ", ".join(f"{name} (for {user})" for name, user in sorted(missing.items()))
        raise PackageError(f"libraries that this system lacks and the package needs: {listed}. See docs/packaging.md")
    return seen


def glibc_of(data: bytes) -> tuple[int, int]:
    """The newest glibc that a compiled file asks for; (0, 0) when none."""
    return max(((int(major), int(minor)) for major, minor in _GLIBC.findall(data)), default=(0, 0))


def newest_glibc(folder: Path) -> tuple[tuple[int, int], str]:
    """The glibc that the files in `folder` ask for, and the name of the file that asks for it."""
    newest, user = (0, 0), ""
    for file in folder.rglob("*"):
        if file.is_file() and (data := file.read_bytes()).startswith(b"\x7fELF") and (asked := glibc_of(data)) > newest:
            newest, user = asked, file.name
    return newest, user
