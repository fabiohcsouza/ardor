"""`uv run python -m ardor.package`: the app of the current project as one file that opens on Linux."""

from __future__ import annotations

import argparse
import platform
import sys
from pathlib import Path

from .appimage import build
from .project import PackageError, read_project
from .tools import need_uv


def _icon(text: str) -> Path:
    file = Path(text)
    if file.suffix not in (".png", ".svg") or not file.is_file():
        raise argparse.ArgumentTypeError(f"{text!r} is not a .png or .svg file")
    return file


def _name(text: str) -> str:
    if not text.strip() or "/" in text or not text.isprintable():
        raise argparse.ArgumentTypeError(f"{text!r} is not a name: it also names the file")
    return text.strip()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m ardor.package", description=__doc__)
    parser.add_argument("--entry", help="the command of [project.scripts] that opens the app")
    parser.add_argument("--name", type=_name, help="the name that people see (default: the project's name)")
    parser.add_argument("--icon", type=_icon, help="a square .png or .svg (default: the first letter of the name)")
    parser.add_argument("--output", type=Path, default=Path("dist"), help="the folder of the result (default: dist)")
    args = parser.parse_args()
    try:
        if (sys.platform, platform.machine()) != ("linux", "x86_64"):
            raise PackageError("this command makes an AppImage and runs on Linux x86_64; see docs/packaging.md")
        need_uv()
        project = read_project(Path.cwd(), args.entry)
        result = build(project, args.name or project.name, args.icon, args.output.resolve())
    except (PackageError, OSError) as error:
        sys.exit(f"error: {error}")
    print(f"{result} ({result.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
