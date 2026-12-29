# Pages and navigation

How to build an app with several pages inside one frame.

Give `App` a dictionary of `pages=` and a `layout=`. Each page is a view. The layout is the frame around them, and
`Outlet()` marks where the current page goes.

```python
from ardor import (
    App,
    AppShell,
    Button,
    Header,
    NavItem,
    Outlet,
    Page,
    PageHeader,
    Sidebar,
    SidebarInset,
    SidebarTrigger,
    State,
    Text,
    navigate,
)


class Todo(State):
    collapsed: bool = False

    def open_about(self) -> None:
        navigate("about")


def home(s: Todo):
    yield PageHeader("Tasks", Button("About this app", on_click=Todo.open_about))
    yield Text("Nothing to do.")


def about(s: Todo):
    yield PageHeader("About")
    yield Button("Back", icon="arrow-left", to=-1)


def shell(s: Todo):
    with AppShell():
        with Sidebar(title="Tasks", icon="box", collapsed=s.collapsed):
            yield NavItem("Home", icon="house", to="home")
            yield NavItem("About", icon="info", to="about")
        with SidebarInset():
            with Header():
                yield SidebarTrigger(Todo.collapsed)
            with Page():
                yield Outlet()


if __name__ == "__main__":
    App(Todo(), pages={"home": home, "about": about}, layout=shell, title="Tasks").run()
```

![The app with its sidebar, header and the Tasks page](../../assets/images/guide-pages.png)

## Moving between pages

- `NavItem(to="about")` goes to the page and marks itself as current.
- `Button(to="about")` goes to the page. `to=-1` goes back.
- In a handler, `navigate("about")`, `navigate(-1)` goes back and `navigate(1)` goes forward.
- The back and forward buttons of the mouse work too.

`current_page()` returns the name of the current page, in a view or in a handler. In a handler it is the page from
before any `navigate` made there.

## The first page

The app opens on the first page of the dictionary. `start="about"` changes that, and so does `--page about` on the
command line.

## The frame

`AppShell` draws the sidebar and the bars, and puts `SidebarInset` in a panel. Below 48rem the sidebar turns into a
drawer. A `BottomNav` as the last child of the shell shows only on such a narrow window.

## Collapsed sidebar

`Sidebar(collapsed=...)` shrinks to a 3rem rail. The brand keeps its logo and hides its name and subtitle; item
labels, badges and group labels hide.

Inside a `SidebarGroup`, only `NavItem` and `NavAction` children stay in the rail, as centered icons with a tooltip.
Any other child (`Select`, `Input`, `Tree`, `Row`) is hidden instead of squeezed. Give the group
`collapsed=(NavItem(...), ...)` and it shows those icons in place of its wider children while collapsed — useful for
a space switcher or a page tree whose first level becomes icons. The `SidebarFooter` keeps icon-only buttons,
`SidebarTrigger` and avatars; its other content hides. In a narrow window the sidebar is a drawer and shows the wide
content, even when `collapsed` is true.

```python
from ardor import App, NavItem, Select, Sidebar, SidebarFooter, SidebarGroup, SidebarTrigger, State


class Library(State):
    collapsed: bool = False
    space: str = "books"


def view(s: Library):
    with Sidebar(title="Library", icon="book-open", collapsed=s.collapsed):
        with SidebarGroup("Space", collapsed=(NavItem("Books", icon="book-open"), NavItem("Work", icon="briefcase"))):
            yield Select(s.space, [("books", "Books"), ("work", "Work")])
        with SidebarGroup("Folders"):
            yield NavItem("Reading list", icon="bookmark")
        with SidebarFooter():
            yield SidebarTrigger(Library.collapsed)


if __name__ == "__main__":
    App(Library(), view).run()
```

The [admin example](../examples/admin.md) is a complete app built this way.
