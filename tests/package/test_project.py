"""Reading the project: the command that opens the app, and what is said when there is none."""

from pathlib import Path

import pytest

from ardor.package.project import PackageError, read_project

BUILD = '[build-system]\nrequires = ["hatchling"]\nbuild-backend = "hatchling.build"\n'


def project(folder: Path, text: str) -> Path:
    (folder / "pyproject.toml").write_text(text, "utf-8")
    return folder


def test_the_only_command_is_the_entry(tmp_path: Path) -> None:
    text = '[project]\nname = "hello"\n[project.gui-scripts]\nopen = "hello:main"\n'
    found = read_project(project(tmp_path, BUILD + text))
    assert (found.name, found.entry, found.locked) == ("hello", "open", False)


def test_with_several_commands_the_one_with_the_project_name_wins(tmp_path: Path) -> None:
    text = '[project]\nname = "hello"\n[project.scripts]\ntool = "a:b"\n[project.gui-scripts]\nhello = "a:c"\n'
    assert read_project(project(tmp_path, BUILD + text)).entry == "hello"
    assert read_project(tmp_path, "tool").entry == "tool"


def test_a_lock_is_noticed(tmp_path: Path) -> None:
    (tmp_path / "uv.lock").touch()
    assert read_project(project(tmp_path, BUILD + '[project]\nname = "a"\nscripts = {a = "a:b"}\n')).locked


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("name = ", "pyproject.toml"),
        ("[tool.x]\n", "no `name`"),
        ('[project]\nname = "a"\nscripts = {a = "a:b"}\n', r"no \[build-system\]"),
        (BUILD + '[project]\nname = "a"\n', r"\[project.scripts\]"),
        (BUILD + '[project]\nname = "a"\nscripts = {b = "a:b", c = "a:c"}\n', "--entry: b, c"),
    ],
)
def test_what_is_wrong_is_said(tmp_path: Path, text: str, said: str) -> None:
    with pytest.raises(PackageError, match=said):
        read_project(project(tmp_path, text))


def test_a_folder_without_a_project(tmp_path: Path) -> None:
    with pytest.raises(PackageError, match="run this in the folder of the project"):
        read_project(tmp_path)
