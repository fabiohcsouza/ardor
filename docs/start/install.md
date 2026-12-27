# Install

How to install ardor and what each system needs.

You need Python 3.14 or newer.

=== "uv"

    ```bash
    uv add pyardor
    ```

=== "pip"

    ```bash
    pip install pyardor
    ```

The package is `pyardor`. You import it as `ardor`.

## What each system needs

=== "Linux"

    The window is Qt WebEngine. Qt is installed with `pyardor`, so there is nothing to add on a normal desktop.
    Qt needs glibc 2.34 or newer on x86_64, and 2.39 or newer on ARM64.

    A bare container or CI image lacks libraries that a desktop has. See
    [System packages for CI](../packaging.md#system-packages-for-ci).

=== "Windows"

    The window is WebView2. Windows 11 includes it.

=== "macOS"

    The window is WKWebView, which is part of macOS. There is no tray icon.

## See the components

The showcase is an app with every component, its variations and its code. This runs it without installing anything
in your project:

```bash
uvx --from pyardor demo
```

```bash
uvx --from pyardor demo --web                  # in the browser
uvx --from pyardor demo --page button          # opens on one page
uvx --refresh --from pyardor demo              # the newest version, when uv kept an old one
uvx --from pyardor demo --headless --screenshot demo.png --page button   # a picture, no window
```

## Useful commands

In your project:

```bash
uv run python app.py --dev                     # reloads when you save
uv run python app.py --smoke 3 --headless      # opens out of sight and says if the page mounted
uv run python -m ardor.package --name MyApp    # makes an AppImage (Linux), see Packaging
```

To teach an agent such as Claude Code or Codex to write ardor apps:

```bash
npx skills add fabiohcsouza/ardor -g
```

Next: [First app](first-app.md).
