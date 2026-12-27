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

Add `--web` to open it in the browser.

Next: [First app](first-app.md).
