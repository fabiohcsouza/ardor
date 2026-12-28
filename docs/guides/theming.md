# Theming

How to change colors, light and dark mode, and density.

## Light and dark

`theme="system"` is the default and follows the system. `ThemeToggle()` switches between light and dark, and
`set_theme("dark")` does it from a handler.

## Your colors

The theme is a set of CSS variables with the names of shadcn/ui, such as `primary`, `background`, `muted` and `radius`.
`tokens=` changes them in both modes, `tokens_dark=` only in dark.

```python
from ardor import App, Button, State, Text, ThemeToggle, set_theme


class Brand(State):
    def night(self) -> None:
        set_theme("dark")


def view(s: Brand):
    yield ThemeToggle()
    yield Text("Invoices", size="xl")
    yield Button("New", variant="primary")
    yield Button("Dark", on_click=Brand.night)


if __name__ == "__main__":
    App(
        Brand(),
        view,
        tokens={"primary": "oklch(0.5 0.2 262)", "primary_foreground": "oklch(0.985 0 0)", "radius": "0.3rem"},
        tokens_dark={"primary": "oklch(0.7 0.15 262)", "primary_foreground": "oklch(0.145 0 0)"},
        density="compact",
    ).run()
```

An underscore in a token name stands for a hyphen. A pair of text and background colors with low contrast is logged as
a warning.

`density="compact"` suits an app with much on screen.

## Let the user choose

`Appearance` is a panel with mode, base color, accent, radius, scale, page width and animations. Bind it to a `Look` field.

Page width acts on the content of every `Page`: `compact` centers it at 40rem, `default` at `--page-width` (72rem when
the CSS of the app does not set it), and `large`, the
start, uses the whole area.

```python
from ardor import App, Appearance, Card, Look, State


class Settings(State):
    look: Look = Look()


def view(s: Settings):
    with Card(title="Appearance"):
        yield Appearance(Settings.look, heading=False)


if __name__ == "__main__":
    App(Settings(), view).run()
```

The choice holds while the panel is on screen. Save `state.look` if it has to last.

`App(store="name")` keeps the theme set with `set_theme` for the next start.

## Fonts

The font stack starts with Geist and falls back to the system font when Geist is not installed. To use another font,
set the `font_sans` and `font_mono` tokens. To ship a font file, declare it with `@font-face` in `css=`.

## Your own CSS

Use the variables, not fixed colors, so that every theme and dark mode keep working. See
[Custom HTML, CSS and JS](custom-html-css-js.md).
