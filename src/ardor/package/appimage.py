"""Builds the AppImage: a standalone Python with the app installed in it, and the libraries that Qt's wheel lacks."""

from __future__ import annotations

import shutil
import sys
from html import escape
from importlib.metadata import distributions
from pathlib import Path
from tempfile import TemporaryDirectory

from . import libraries, qt, tools
from .project import PackageError, Project

OLDEST_BUILD = (2, 35)  # the glibc of Ubuntu 22.04; Qt's wheel alone asks for 2.34
UNUSED_PYTHON = (
    "include",
    "lib/libpython*",  # for programs that embed Python; `bin/python3` has it inside
    "lib/python*/ensurepip",
    "lib/python*/idlelib",
    "lib/python*/site-packages/pip*",
)
# -I: the user's PYTHON* variables and ~/.local packages are not the app's
APP_RUN = """#!/bin/sh
here=$(dirname "$(readlink -f "$0")")
exec "$here/python/bin/python3" -I "$here/python/bin/{entry}" "$@"
"""
DESKTOP = """[Desktop Entry]
Type=Application
Name={name}
Exec={entry}
Icon={entry}
StartupWMClass={entry}
Categories=Utility;
"""
LETTER_ICON = """<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">
<rect width="256" height="256" rx="56" fill="#18181b"/>
<text x="128" y="172" font-family="sans-serif" font-size="128" text-anchor="middle" fill="#fafafa">{letter}</text>
</svg>
"""


def build(project: Project, name: str, icon: Path | None, output: Path) -> Path:
    """Make `<name>-<version>-x86_64.AppImage` in `output` and return its path."""
    output.mkdir(parents=True, exist_ok=True)
    # beside the result, not in /tmp, which may be a small disk in memory
    with TemporaryDirectory(prefix=".appimage-", dir=output) as work:
        appdir = Path(work) / "AppDir"
        site = install(project, appdir, Path(work))
        add_libraries(site)
        write_entry(appdir, project.entry, name, icon)
        check_glibc(appdir)
        open_to_all(appdir)
        version = next(d.version for d in distributions(name=project.name, path=[str(site)]))
        result = output / f"{name.replace(' ', '-')}-{version}-x86_64.AppImage"
        tool = tools.download(tools.APPIMAGETOOL, Path(work) / "appimagetool")
        runtime = tools.download(tools.RUNTIME, Path(work) / "runtime")
        # extracted: the tool is an AppImage too, and a container has no FUSE
        options = ("--appimage-extract-and-run", "--no-appstream", "--runtime-file", runtime)
        # TMPDIR: where the tool extracts itself, and it does not clean up
        tools.run(tool, *options, appdir, result, ARCH="x86_64", TMPDIR=work)
    return result


def install(project: Project, appdir: Path, work: Path) -> Path:
    """Put Python and the app in `appdir`; returns the folder of its packages."""
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    request = f"cpython-{version}-linux-x86_64-gnu"
    tools.run("uv", "python", "install", "--no-bin", "--compile-bytecode", "--install-dir", work / "uv", request)
    installed = next(folder for folder in (work / "uv").glob("cpython-*") if not folder.is_symlink())
    appdir.mkdir()
    home = installed.move(appdir / "python")
    for pattern in UNUSED_PYTHON:
        for path in home.glob(pattern):
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
    pip = ("uv", "pip", "install", "--python", home / "bin/python3", "--break-system-packages", "--compile-bytecode")
    if project.locked:
        wanted = work / "requirements.txt"
        export = ("--locked", "--no-default-groups", "--no-editable", "--no-emit-project", "--output-file", wanted)
        tools.run("uv", "export", "--quiet", *export, cwd=project.folder)
        tools.run(*pip, "--requirements", wanted, cwd=project.folder)
        tools.run(*pip, "--no-deps", project.folder, cwd=project.folder)
    else:
        print("no uv.lock: the newest versions go in the package")
        tools.run(*pip, project.folder, cwd=project.folder)
    if not (home / "bin" / project.entry).is_file():
        raise PackageError(f"installing the project made no command {project.entry!r}")
    return home / f"lib/python{version}/site-packages"


def add_libraries(site: Path) -> None:
    """Copy what Qt loads from this system, and leave out the parts of Qt that nothing uses."""
    pyside = site / "PySide6"
    if not pyside.is_dir():
        raise PackageError("PySide6 was not installed: is `pyardor` in the project's dependencies?")
    system = libraries.system_libraries(tools.library_cache())
    modules = qt.other_modules(site)
    roots = [*qt.roots(pyside, modules), *libraries.nss_modules(system)]
    used = libraries.closure(roots, system | qt.bundled(site), tools.needed)
    if modules:
        print(f"PySide6 stays whole: the code names {', '.join(modules)}")
    else:
        qt.trim(pyside, used)
    copies = [file.copy_into(pyside / "Qt/lib") for file in used if not file.is_relative_to(site)]
    tools.patchelf("--set-rpath", "$ORIGIN", *copies)  # each one finds the others beside it


def write_entry(appdir: Path, entry: str, name: str, icon: Path | None) -> None:
    """The files that an AppImage must have at its root: what runs, the menu entry and the icon."""
    run = appdir / "AppRun"
    run.write_text(APP_RUN.format(entry=entry), "utf-8")
    run.chmod(0o755)
    (appdir / f"{entry}.desktop").write_text(DESKTOP.format(name=name, entry=entry), "utf-8")
    if icon is None:
        (appdir / f"{entry}.svg").write_text(LETTER_ICON.format(letter=escape(name[0].upper())), "utf-8")
    else:
        icon.copy(appdir / f"{entry}{icon.suffix}")


def check_glibc(appdir: Path) -> None:
    """Say which systems can open the result."""
    (major, minor), user = libraries.newest_glibc(appdir)
    print(f"the package needs glibc {major}.{minor} or newer (from {user})")
    if (major, minor) > OLDEST_BUILD:
        print("warning: Ubuntu 22.04 and Debian 12 may not open it. Build on Ubuntu 22.04 to reach them")


def open_to_all(appdir: Path) -> None:
    """Everybody can read the files: PySide6 has a folder that only its owner opens."""
    for file in (appdir, *appdir.rglob("*")):
        if not file.is_symlink():
            mode = file.stat().st_mode
            file.chmod(mode | (0o555 if file.is_dir() or mode & 0o100 else 0o444))
