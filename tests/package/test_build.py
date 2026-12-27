"""The files at the root of the AppImage, the downloads and the command, with no network and no build."""

import hashlib
import sys
from pathlib import Path

import pytest

from ardor.package import __main__ as command
from ardor.package import appimage, tools
from ardor.package.project import PackageError

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the package is made on Linux")


def test_the_root_has_what_runs_the_menu_entry_and_a_letter_as_icon(tmp_path: Path) -> None:
    appimage.write_entry(tmp_path, "hello", "Hello & co", None)
    assert '/python/bin/hello" "$@"' in (tmp_path / "AppRun").read_text("utf-8")
    assert (tmp_path / "AppRun").stat().st_mode & 0o111
    assert "Name=Hello & co\nExec=hello\nIcon=hello\n" in (tmp_path / "hello.desktop").read_text("utf-8")
    assert ">H</text>" in (tmp_path / "hello.svg").read_text("utf-8")


def test_the_icon_of_the_app_takes_the_name_of_the_entry(tmp_path: Path) -> None:
    icon = tmp_path / "logo.png"
    icon.write_bytes(b"png")
    appimage.write_entry(tmp_path, "hello", "Hello", icon)
    assert (tmp_path / "hello.png").read_bytes() == b"png"


def test_a_newer_glibc_is_a_warning(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file = tmp_path / "lib.so"
    file.write_bytes(b"\x7fELF GLIBC_2.35\0")
    appimage.check_glibc(tmp_path)
    assert "glibc 2.35 or newer (from lib.so)" in (said := capsys.readouterr().out)
    assert "warning" not in said
    file.write_bytes(b"\x7fELF GLIBC_2.38\0")
    appimage.check_glibc(tmp_path)
    assert "warning" in capsys.readouterr().out


def test_every_file_can_be_read_by_everybody(tmp_path: Path) -> None:
    folder, program, text = tmp_path / "a", tmp_path / "a/run", tmp_path / "a/text"
    folder.mkdir()
    program.touch(0o700)
    text.touch(0o600)
    folder.chmod(0o700)
    appimage.open_to_all(tmp_path)
    assert [path.stat().st_mode & 0o777 for path in (folder, program, text)] == [0o755, 0o755, 0o644]


def test_a_download_that_changed_is_refused(tmp_path: Path) -> None:
    source = tmp_path / "tool"
    source.write_bytes(b"tool")
    digest = hashlib.sha256(b"tool").hexdigest()
    assert tools.download((source.as_uri(), digest), tmp_path / "got").read_bytes() == b"tool"
    with pytest.raises(PackageError, match="not the expected file"):
        tools.download((source.as_uri(), "0" * 64), tmp_path / "other")
    assert not (tmp_path / "other").exists()
    with pytest.raises(PackageError, match="did not download"):
        tools.download(((tmp_path / "none").as_uri(), digest), tmp_path / "other")


def test_a_program_that_fails_is_an_error() -> None:
    assert tools.run(sys.executable, "-c", "print('hi')").strip() == "hi"
    with pytest.raises(PackageError, match=r"failed \(exit code 3\)"):
        tools.run(sys.executable, "-c", "raise SystemExit(3)")


def test_the_command_says_that_uv_is_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["ardor.package"])
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(command.platform, "machine", lambda: "x86_64")
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(SystemExit, match="`uv` is not in the PATH"):
        command.main()


def test_the_command_runs_on_linux_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["ardor.package"])
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(SystemExit, match="runs on Linux x86_64"):
        command.main()


@pytest.mark.parametrize("name", ["", " ", "../Hello", "a/b", "Hello\nExec=other"])
def test_a_name_that_cannot_name_a_file_is_refused(
    name: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["package", "--name", name])
    with pytest.raises(SystemExit):
        command.main()
    assert "is not a name" in capsys.readouterr().err


def test_an_output_that_is_a_file_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text = '[build-system]\nrequires = []\n[project]\nname = "a"\nscripts = {a = "a:b"}\n'
    (tmp_path / "pyproject.toml").write_text(text)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(command.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(command, "need_uv", lambda: None)
    monkeypatch.setattr(sys, "argv", ["package", "--output", "pyproject.toml"])
    with pytest.raises(SystemExit, match=r"error: .*pyproject\.toml"):
        command.main()
