# Projects

Pillar, a project manager.

![Project manager in the dark theme: four-column Kanban board with cards, assignee and due date](../../assets/images/projects.png)

It has a `Kanban` board with a filter and a new task form in a `Drawer`, a team page with `TransferList` and masked
fields, a code review with `Diff`, attachments with `FileUpload` and a `Tour` that opens first.

```bash
uv run python -m examples.projects
```

## Files worth reading

All in [`examples/projects`](https://github.com/fabiohcsouza/ardor/tree/master/examples/projects). It has the same
layout as [Admin](admin.md): `app.py`, `state.py`, `layout.py`, `pages/` and `components/`.

The board page, whole:

```python
--8<--
examples/projects/pages/board.py
--8<--
```
