# Logs

A log reader that filters by level and text and follows the file as it grows.

![Log reader with search, level filter and a table of lines](../../assets/images/logs.png)

It uses only ready-made components, with no HTML or JavaScript of its own.

```bash
uv run python examples/logs.py          # a demo log that grows
uv run python examples/logs.py app.log  # your own file
```

## Files worth reading

[`examples/logs.py`](https://github.com/fabiohcsouza/ardor/blob/master/examples/logs.py). Look at `LogView.tail`, which
reads only what was added to the file, and at `open_file` in `ask_open`.
