# Admin

Aurora, a store dashboard that you can use as a starting point.

![Store dashboard with sidebar, four metric cards, area chart and recent activity](../../assets/images/admin.png)

It has an overview with metrics and charts, orders in a `DataTable`, customers with a checked form, a Markdown report
with a diagram, appearance settings and a command palette on Ctrl+K.

```bash
uv run python -m examples.admin
```

## Files worth reading

All in [`examples/admin`](https://github.com/fabiohcsouza/ardor/tree/master/examples/admin):

| File          | What is in it                                  |
| ------------- | ---------------------------------------------- |
| `app.py`      | the pages, the theme and the shortcuts         |
| `state.py`    | every field and handler                        |
| `layout.py`   | the frame around the pages                     |
| `pages/`      | one file per page                              |
| `components/` | pieces used in more than one place             |
| `data.py`     | sample data, with no UI                        |

The orders page, whole:

```python
--8<--
examples/admin/pages/orders.py
--8<--
```
