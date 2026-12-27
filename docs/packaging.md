# Packaging an app

How to ship an app built on ardor as a single program or an installer. Every recipe uses the sample app below.

## The sample app

```text
hello/
├── pyproject.toml
├── LICENSE
├── CHANGELOG
└── src/hello/
    ├── __init__.py
    └── __main__.py
```

`src/hello/__main__.py`:

```python
from ardor import App, Button, Column, State, Text


class Counter(State):
    count: int = 0

    def inc(self) -> None:
        self.count += 1


def view(s: Counter):
    with Column(align="center", justify="center", grow=True, gap=4):
        yield Text(str(s.count), size="xl", weight="bold")
        yield Button("Add", on_click=Counter.inc, variant="primary")


def main() -> None:
    App(Counter(), view, title="Hello").run()


if __name__ == "__main__":
    main()
```

`pyproject.toml`:

```toml
[project]
name = "hello"
version = "0.0.1"
description = "Sample ardor app."
requires-python = ">=3.14"
license = "MIT"
license-files = ["LICENSE"]  # Briefcase reads the PEP 639 fields
dependencies = ["pyardor"]

[project.scripts]
hello = "hello.__main__:main"

[dependency-groups]
dev = ["pyinstaller", "briefcase"]

[build-system]
requires = ["uv_build>=0.9,<0.20"]
build-backend = "uv_build"

[tool.briefcase]
project_name = "Hello"
bundle = "com.example"
version = "0.0.1"

[tool.briefcase.app.hello]
formal_name = "Hello"
description = "Sample ardor app."
sources = ["src/hello"]
requires = ["pyardor"]

[tool.briefcase.app.hello.windows]
requirement_installer_args = ["--no-binary", "proxy-tools"]  # see "Wheel-only installs"
```

## Pick your system

=== "Windows"

    A one-folder build with [PyInstaller](#pyinstaller); for an `.msi`, see [Briefcase](#briefcase).

    ```powershell
    uv run pyinstaller --noconfirm --windowed --name hello --collect-data ardor src\hello\__main__.py
    ```

=== "Linux"

    One file that runs without Python, as an [AppImage](#appimage).

    ```sh
    uv run python -m ardor.package --name Hello
    ```

=== "Android"

    A debug APK with [Briefcase](#android), from a project set up like `examples/android`.

    ```sh
    cd examples/android
    uvx --python 3.14 briefcase package android -p debug-apk
    ```

## Check a build

Every build below is checked without showing a window:

```sh
./hello --headless --smoke 3          # prints {"mode": "native", "mounted_nodes": 4, "ok": true}
./hello --screenshot shot.png         # saves a PNG of the page and closes
```

`--smoke` reports `"ok": false` when the page did not mount, which is what a missing `static/` folder looks like.

## PyInstaller

ardor loads its page from package data (`ardor/static`, `ardor/libs`). PyInstaller does not collect it by itself:
`--collect-data ardor` is the one flag the app needs. Existing hooks cover pywebview and PySide6.

Linux, one folder (`dist/hello/hello`, about 670 MB with Qt WebEngine):

```sh
uv run pyinstaller --noconfirm --windowed --name hello --collect-data ardor src/hello/__main__.py
```

Linux, one file (`dist-onefile/hello`, about 260 MB, slower start while it unpacks):

```sh
uv run pyinstaller --noconfirm --windowed --onefile --name hello --collect-data ardor --distpath dist-onefile \
  src/hello/__main__.py
```

Windows uses the system WebView2 (built into Windows 11), so the build is the same command with `.exe` output;
`--windowed` drops the console window:

```powershell
uv run pyinstaller --noconfirm --windowed --name hello --collect-data ardor src\hello\__main__.py
uv run pyinstaller --noconfirm --windowed --onefile --name hello --collect-data ardor --distpath dist-onefile `
  src\hello\__main__.py
```

The one-file `hello.exe` (about 17 MB) is the portable build: copy it and run it, nothing to install.
A `--windowed` exe has no console, so `--smoke` prints nothing there; check it with `--screenshot`.

## AppImage

One command makes one file that people open on Linux, with no Python and nothing to install. In the project's folder:

```sh
uv run python -m ardor.package --name Hello
```

The sample app becomes `dist/Hello-0.0.1-x86_64.AppImage`, about 185 MB. Inside are a standalone Python, the app with
the versions of `uv.lock`, and the system libraries that Qt opens but its wheel does not bring. The parts of Qt that no
window uses (Designer, QML, 3D) are left out. When the code of the app, or of a package it installs, names another Qt
module, such as `QtMultimedia`, all of Qt stays and the file has about 255 MB.

| Option     | What it is                                               | Default                                         |
| ---------- | -------------------------------------------------------- | ----------------------------------------------- |
| `--entry`  | the command of `[project.scripts]` that opens the app    | the only one, or the one named like the project |
| `--name`   | the name that people see, also in the name of the file   | the project's name                              |
| `--icon`   | a square `.png` or `.svg`                                | the first letter of the name                    |
| `--output` | the folder of the result                                 | `dist`                                          |

Build on **Ubuntu 22.04**. A file opens only where glibc is at least as new as its libraries ask, and they come from the
system that builds. The command prints the version that the result needs: 2.34 when built there, the same as Qt's wheel,
which covers Ubuntu 22.04, Debian 12 and any newer system. It warns when a newer build system raised that above 2.35.

The build needs these packages, and stops with the names of the libraries that are missing:

```sh
sudo apt-get install -y --no-install-recommends file libnss3 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 \
  libxcb-shape0 libxcb-xkb1 libxkbcommon-x11-0 libxkbfile1 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
  libxtst6 libbrotli1 libwayland-cursor0 libwayland-egl1
```

An AppImage mounts itself with FUSE. Without it (containers, CI), put `--appimage-extract-and-run` first:

```sh
./dist/Hello-0.0.1-x86_64.AppImage --appimage-extract-and-run --headless --smoke 3
```

That way it unpacks about 510 MB into `$TMPDIR` (or `/tmp`) and leaves them there.

What every desktop has stays out of the file, because a copy would not match the system: glibc, the video driver and
what it loads (OpenGL, X11, Wayland), sound, fonts, GLib, D-Bus, Kerberos, certificates and time zones. A bare container
has none of that, and needs this to open the file:

```sh
apt-get install -y --no-install-recommends libegl1 libgl1 libglib2.0-0 libdbus-1-3 libasound2 libgssapi-krb5-2 \
  libfontconfig1 tzdata ca-certificates                                                 # Ubuntu 22.04, Debian 12
dnf install -y mesa-libEGL mesa-libGL glib2 dbus-libs alsa-lib krb5-libs fontconfig dejavu-sans-fonts    # Fedora
```

Limits: x86_64 only, and Chromium does not start as root.

### Why this way

| Option                     | What it gives                           | Why not                                                             |
| -------------------------- | --------------------------------------- | ------------------------------------------------------------------- |
| **Standalone Python + uv** | one file, on any system with glibc 2.34 | chosen                                                              |
| Briefcase, AppImage        | one file                                | its docs discourage it: it breaks binary wheels                     |
| Briefcase, system package  | a `.deb`, `.rpm` or Arch package        | one build per distribution, with the Python of that system          |
| Flatpak                    | one file or a store, updates, a sandbox | the user needs Flatpak and its runtime; the tray needs a permission |
| python-appimage            | a ready Python in an AppImage           | leaves out the system libraries that the wheels need                |
| appimage-builder           | an AppImage with libraries from `apt`   | last stable release in 2022                                         |
| PyInstaller + appimagetool | one file                                | a hand-made AppDir, and about 240 MB                                |

## Briefcase

[Briefcase](https://briefcase.readthedocs.io) builds native installers from the `[tool.briefcase]` block above.
It warns and stops on a few things the app must have: `license` and `license-files` in `[project]`, and a changelog
file (`CHANGELOG`, plain name; Arch's `makepkg` looks for that exact name).

Linux system package (on the distribution it targets; Briefcase's Python must be the system `python3` version):

```sh
uv sync -p /usr/bin/python3
uv run briefcase create linux system
uv run briefcase build linux system
uv run briefcase package linux system --adhoc-sign
```

Windows `.msi` (Briefcase needs `git` on the PATH and downloads WiX itself). On Windows Briefcase installs wheels
only, so the `requirement_installer_args` line in the block above is required:

```powershell
uv run briefcase create windows
uv run briefcase build windows
uv run briefcase package windows --adhoc-sign
```

The installer lands in `dist\Hello-0.0.1.msi`, about 16 MB.

## Android

The same `App(...).run()` works in an Android app. Briefcase makes the APK and its first run downloads a JDK and the
Android SDK, whose licences it asks you to accept. The app has the server of `--web` inside it, on 127.0.0.1 with a token,
and Toga's web view shows it.

`examples/android` is a whole project, for the app in `examples/pocket`. The part that Android needs:

```toml
[tool.briefcase.app.hello.android]
requires = ["pyardor>=0.0.51", "toga-android==0.6.0"]
base_theme = "Theme.Material3.DayNight"
android_abis = ["arm64-v8a", "x86_64"]
build_gradle_dependencies = ["androidx.appcompat:appcompat:1.7.1", "com.google.android.material:material:1.13.0"]
```

```sh
cd examples/android
uvx --python 3.14 briefcase package android -p debug-apk
```

The APK lands in `dist/Pocket-0.0.1.debug.apk`, about 48 MB with the two processors above; one of them (`arm64-v8a` is
that of phones, `x86_64` that of the emulator) makes it smaller. After a change in the code, run
`briefcase update android` before `package`. An app for the store is an `aab`, signed: see Briefcase's
[Android page](https://briefcase.readthedocs.io/en/stable/reference/platforms/android/gradle.html).

- `run()` returns at once on Android, which has its own loop. Leave it as the last line.
- When the system theme or the language changes Android starts the screen again; the state stays.
- `open_file`, `save_file` and the file fields do not work: Toga's web view has no file picker and no downloads.
  `notify` shows a toast. `Tray`, `Menu` and `open_window` are those of `--web`.
- `Terminal` and `LanguageServers` need programs that a phone does not have.

## Wheel-only installs

pywebview requires `proxy-tools`, which is published as a source archive only. pywebview imports it at startup, so
it cannot be left out. An install that refuses source builds fails:

```text
$ uv pip install --only-binary :all: pyardor
  Because proxy-tools==0.1.0 has no usable wheels ...
```

Allow that one package to build from source (it is pure Python and builds in a second):

```sh
uv pip install --only-binary :all: --no-binary proxy-tools pyardor
pip install --only-binary :all: --no-binary proxy-tools pyardor
```

`uv sync` builds it from source by default, so the PyInstaller recipe needs no flag. Briefcase does the same on
Linux; on Windows it installs wheels only and needs the `requirement_installer_args` line shown in the sample app.

## Licences

The wheel ships the licence of each bundled library next to its code: `ardor/libs/<name>/LICENSE` (CodeMirror MIT,
Leaflet BSD-2-Clause, Mermaid MIT, pdf.js Apache-2.0, xterm.js MIT) and `ardor/static/LUCIDE-LICENSE.txt` (Lucide ISC).
PyInstaller's `--collect-data ardor` and Briefcase copy them into the build with the rest of the package.
The same files are listed in the wheel's `dist-info/licenses`.
An app that ships ardor must keep those files and its own `LICENSE`.

## System packages for CI

Ubuntu, to build and run a Linux build headless (the same list ardor's own CI installs):

```sh
sudo apt-get update
sudo apt-get install -y xvfb libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libnss3 libxcomposite1 \
  libxdamage1 libxrandr2 libxtst6 libxkbfile1 libasound2t64 libdbus-1-3 libfontconfig1 libxcb-cursor0
```

`--screenshot` and `--headless` use Qt's offscreen platform, so they run with no display; `xvfb-run -a` is only
needed for a window that is shown. Windows runners need nothing extra: WebView2 is part of the system.
