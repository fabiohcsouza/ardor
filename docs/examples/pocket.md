# Pocket

An expense tracker made for a phone.

![Pocket on Android: home, budgets, the form for an expense over the keyboard, and the list in the dark theme](../../assets/images/pocket_android.png)

It has a bottom bar, a form in a `Drawer`, filters, budgets and an undo after adding an expense.

```bash
uv run python -m examples.pocket
uv run python -m examples.pocket --screenshot pocket.png --size 390x844
```

[`examples/android`](https://github.com/fabiohcsouza/ardor/tree/master/examples/android) makes its APK. See
[Android](../guides/android.md).

## Files worth reading

All in [`examples/pocket`](https://github.com/fabiohcsouza/ardor/tree/master/examples/pocket). `layout.py` shows one
frame for a phone and a wide window:

```python
--8<--
examples/pocket/layout.py
--8<--
```
