# Forms

How to collect input and check it.

```python
from ardor import App, Button, Checkbox, Column, Field, Form, Input, Number, RadioGroup, Select, State, toast


class Signup(State):
    name: Field = Field()
    phone: Field = Field()
    seats: int = 1
    plan: str = "free"
    country: str = "br"
    agreed: bool = False
    name_error: str = ""

    def save(self) -> None:
        self.name_error = "" if self.name.value.strip() else "Write your name"
        if not self.name_error:
            toast(f"Saved {self.name.value}", tone="success")


def view(s: Signup):
    with Column(pad=6, max_width=480), Form(on_submit=Signup.save):
        yield Input(s.name, label="Name", error=s.name_error or None, key="name")
        yield Input(s.phone, label="Phone", mask="phone", key="phone")
        yield Number(Signup.seats, label="Seats", min=1, max=20)
        yield RadioGroup(Signup.plan, [("free", "Free"), ("team", "Team")], label="Plan")
        yield Select(Signup.country, [("br", "Brazil"), ("pt", "Portugal")], label="Country")
        yield Checkbox(Signup.agreed, "I accept the terms")
        yield Button("Create", submit=True, variant="primary", disabled=not s.agreed)


if __name__ == "__main__":
    App(Signup(), view).run()
```

![The form: name, phone, seats, plan, country, terms and a Create button that waits for the terms](../../assets/images/guide-forms.png)

## Binding

- `Input` and `TextArea` bind to a `Field` of the state: `Input(s.name)`. Read the text in `s.name.value`.
- `Number`, `Select`, `Switch`, `Checkbox`, `RadioGroup`, `DatePicker` and the others bind to the field read on the
  class: `Number(Signup.seats)`.
- Any of them also takes a plain value with `on_change=`, when the handler has to decide what to store.

## Sending

`Form` emits `on_submit` when you press Enter in a field or click a `Button(submit=True)`.

## Checking

ardor checks what the page sends before it reaches your state: the type, the options of a `Select`, the minimum and
maximum of a `Number`. Your rules, such as a required name, go in the handler. Show the result with `error=`.

`mask=` formats while the user types. `0` is a digit, `A` a letter, `*` any character. There are shortcuts, such as
`"phone"`, `"cpf"` and `"date"`. The state receives the masked text, and `unmask(text)` removes the punctuation.

## Slow handlers

An `Input` sends each key to Python. When the handler behind it is slow, add `debounce=300` to wait until the typing
stops.
