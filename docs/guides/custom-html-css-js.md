# Custom HTML, CSS and JS

How to add what the library does not have.

## HTML with t-strings

`Html` takes a t-string. What you write in the string is trusted. What comes from `{...}` is data and is escaped for the
place where it lands. An `on...=` attribute takes a Python function. `css=` adds your styles.

```python
from ardor import App, Html, State

CSS = ".hello { border: 1px dashed var(--border); border-radius: var(--radius); padding: 1rem; }"


class Guest(State):
    name: str = "<b>Ana</b>"  # shown as text, never run
    likes: int = 0

    def like(self) -> None:
        self.likes += 1


def view(s: Guest):
    yield Html(t"""<div class="hello">
        <p>Hello, {s.name}</p>
        <button onclick={Guest.like}>Like ({s.likes})</button>
    </div>""")


if __name__ == "__main__":
    App(Guest(), view, css=[CSS]).run()
```

`raw(text)` skips the escaping. Use it only for HTML that you control. A value inside `<script>` or `<style>` raises.

`Element("section", ...)` builds any tag with classes, style and attributes. It does not create `script`, `iframe`,
`object`, `embed`, `base`, `meta` or `link`.

## A component with its own JS

Subclass `JsComponent`. The `script` file registers a kind in the page, and `style` is optional. Both paths are
relative to the Python file of the class.

```js title="meter.js"
UI.kind("meter", {
  leaf: true,
  create(node) {
    const el = UI.h("div", "meter")
    el.textContent = `${node.props.value}%`
    return el
  },
  update(el, prop, value) {
    if (prop === "value") el.textContent = `${value}%`
    return true
  },
})
```

```python title="app.py"
from ardor import App, Button, JsComponent, State


class Meter(JsComponent):
    kind = "meter"
    script = "meter.js"

    def __init__(self, value: int, **props):
        super().__init__(value=value, **props)


class Load(State):
    percent: int = 40

    def more(self) -> None:
        self.percent = min(100, self.percent + 10)


def view(s: Load):
    yield Meter(s.percent)
    yield Button("More", on_click=Load.more)


if __name__ == "__main__":
    App(Load(), view).run()
```

The component may also have `receive(el, name, data)`. A handler calls `send(key, name, data)` to reach it without
changing the state, for values that change very often.

`css=` and `js=` take code or a path to a `.css` or `.js` file, relative to the file of your view. Your CSS goes in
`@layer user`.
