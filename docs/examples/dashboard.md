# Dashboard

Pinger, a server monitor in one file.

![Server dashboard: sidebar, stat cards and cards with a latency chart](../../assets/images/dashboard.png)

It has a collapsible sidebar, cards with a sparkline, a table, a dialog to add a server, a native menu, a command
palette and a check that runs every few seconds. The latencies are made up, so it needs no network.

```bash
uv run python examples/dashboard.py
```

## Files worth reading

[`examples/dashboard.py`](https://github.com/fabiohcsouza/ardor/blob/master/examples/dashboard.py). Look at the
`Pinger` class for `every` and `background`, and at `MENU` for the native menu.
