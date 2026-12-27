"""The programs that make the package: `uv` from the PATH, the others at a fixed version."""

from __future__ import annotations

import asyncio
import hashlib
import os
import shlex
import shutil
from asyncio.subprocess import PIPE
from pathlib import Path
from urllib.request import build_opener

from .project import PackageError

DOWNLOAD_TIMEOUT_S = 60
PATCHELF = "patchelf@0.19.3.0"
APPIMAGETOOL = (
    "https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage",
    "ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0",
)
# what an AppImage starts with; appimagetool downloads the newest one when it is not given
RUNTIME = (
    "https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64",
    "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d",
)


def run(*argv: str | Path, cwd: Path | None = None, **env: str) -> str:
    """Run a program to its end and return what it printed; its errors go to the terminal. No shell reads `argv`."""
    return asyncio.run(_run([str(arg) for arg in argv], cwd, env))


async def _run(argv: list[str], cwd: Path | None, env: dict[str, str]) -> str:
    process = await asyncio.create_subprocess_exec(*argv, stdout=PIPE, cwd=cwd, env=os.environ | env)
    out, _ = await process.communicate()
    if process.returncode:
        raise PackageError(f"`{shlex.join(argv)}` failed (exit code {process.returncode})")
    return out.decode()


def need_uv() -> None:
    if shutil.which("uv") is None:
        raise PackageError("`uv` is not in the PATH: https://docs.astral.sh/uv/getting-started/installation/")


def library_cache() -> str:
    """What `ldconfig -p` prints: the libraries installed on this system."""
    ldconfig = shutil.which("ldconfig", path=os.pathsep.join((os.environ.get("PATH", ""), "/sbin", "/usr/sbin")))
    if ldconfig is None:
        raise PackageError("`ldconfig` is not on this system: build the package on Ubuntu 22.04")
    return run(ldconfig, "-p")


def patchelf(*args: str | Path) -> str:
    return run("uv", "tool", "run", "--quiet", PATCHELF, *args)


def needed(file: Path) -> list[str]:
    """The names of the libraries that a compiled file asks for."""
    return patchelf("--print-needed", file).split()


def download(source: tuple[str, str], to: Path) -> Path:
    """The file of `source` (URL, SHA-256) saved in `to`, ready to run."""
    url, digest = source
    try:
        with build_opener().open(url, timeout=DOWNLOAD_TIMEOUT_S) as answer:
            data = answer.read()
    except OSError as error:
        raise PackageError(f"{url} did not download: {error}") from None
    if (got := hashlib.sha256(data).hexdigest()) != digest:
        raise PackageError(f"{url} is not the expected file: its SHA-256 is {got}, not {digest}")
    to.write_bytes(data)
    to.chmod(0o755)
    return to
