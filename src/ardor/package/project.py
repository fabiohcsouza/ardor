"""What the package needs to know about the app, read from its `pyproject.toml`."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


class PackageError(Exception):
    """The package cannot be made; the text says why and what to do."""


@dataclass(frozen=True)
class Project:
    folder: Path
    name: str
    entry: str  # the command of `[project.scripts]` that opens the app

    @property
    def locked(self) -> bool:
        return (self.folder / "uv.lock").is_file()


def read_project(folder: Path, entry: str | None = None) -> Project:
    """The project in `folder`. `entry` picks one of its commands; by default the only one, or the project's name."""
    file = folder / "pyproject.toml"
    try:
        whole = tomllib.loads(file.read_text("utf-8"))
    except FileNotFoundError:
        raise PackageError(f"no pyproject.toml in {folder}: run this in the folder of the project") from None
    except tomllib.TOMLDecodeError as error:
        raise PackageError(f"{file}: {error}") from None
    table = whole.get("project", {})
    if not (name := table.get("name")):
        raise PackageError(f"{file} has no `name` in [project]")
    if "build-system" not in whole:
        raise PackageError(f"{file} has no [build-system], so the app cannot be installed: see docs/packaging.md")
    return Project(folder, name, _pick(name, table.get("scripts", {}) | table.get("gui-scripts", {}), entry))


def _pick(name: str, scripts: dict[str, str], entry: str | None) -> str:
    if not scripts:
        raise PackageError('the project has no command: add `name = "module:function"` to [project.scripts]')
    if entry is None:
        entry = name if len(scripts) > 1 else next(iter(scripts))
    if entry not in scripts:
        raise PackageError(f"no command {entry!r} in [project.scripts]; choose one with --entry: {', '.join(scripts)}")
    return entry
