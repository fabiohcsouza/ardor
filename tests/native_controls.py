"""Select-like controls, the event calendar and the sidebar row action in the real (headless) window.

    uv run python tests/native_controls.py select-kinds

Used by tests/test_controls_native.py (`uv run pytest -m native`). Each scenario runs in its own process.
"""

from __future__ import annotations

import json
import os
import sys
import time
import traceback
from collections.abc import Callable
from typing import Any, Literal

from native_driver import Page

from ardor import (
    App,
    Appearance,
    Avatar,
    Badge,
    BarChart,
    Block,
    BlockEditor,
    Button,
    Card,
    Carousel,
    ChatInput,
    Checkbox,
    Column,
    Combobox,
    ContextMenu,
    DataGrid,
    DatePicker,
    DropdownMenu,
    Fab,
    Field,
    FloatingPanel,
    Graph,
    GraphNode,
    GridColumn,
    Input,
    Item,
    KeyCapture,
    Look,
    MenuItem,
    MenuSeparator,
    MenuSub,
    NavAction,
    NavItem,
    Number,
    Row,
    Select,
    Shape,
    Sidebar,
    SidebarFooter,
    SidebarGroup,
    SidebarTrigger,
    SidePanel,
    Slider,
    Sortable,
    State,
    Switch,
    Table,
    TableColumn,
    Tabs,
    Text,
    Whiteboard,
    lazy,
)
from ardor import Page as PageBox
from ardor.transport.native import NativeTransport, run_native

# Does a CSS rule change the background of `el` on :hover? (The headless window cannot move a real pointer.)
HELPERS = """
window.hoverRule = (el) => {
  const walk = (rules) => [...rules].some((r) => {
    if (!r.selectorText) return r.cssRules ? walk(r.cssRules) : false;
    if (!r.selectorText.includes(':hover') || !/background/.test(r.style.cssText)) return false;
    return r.selectorText.split(',').some((sel) => {
      if (!sel.includes(':hover')) return false;
      try { return el.matches(sel.replace(/:hover/g, ':not(.never)').trim()); } catch { return false; }
    });
  });
  return [...document.styleSheets].some((sheet) => walk(sheet.cssRules));
};
window.probe = (selector) => {
  const el = [...document.querySelectorAll(selector)].find((e) => e.getBoundingClientRect().width > 0);
  return el && { cursor: getComputedStyle(el).cursor, hover: hoverRule(el) };
};
true
"""

BUTTON = "[...document.querySelectorAll('.ui-button')].find(b => b.textContent.trim() === '%s').click()"
# page: the steps that open the controls (one JS each, with a pause between), then what must show a pointer and lift
KINDS = {
    "select": (["document.querySelector('.ui-select-trigger').click()"], [".ui-select-trigger", ".ui-option"]),
    "combobox": (
        [
            "const i = document.querySelector('.ui-combobox-input'); i.focus();"
            " i.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowDown', bubbles: true}))"
        ],
        [".ui-option"],
    ),
    "dropdown-menu": (
        ["document.querySelector('.ui-menu-wrap > button').click()"],
        [".ui-menu-wrap > button", ".ui-menu-item"],
    ),
    "menubar": (["document.querySelector('.ui-menubar-trigger').click()"], [".ui-menubar-trigger", ".ui-menu-item"]),
    "data-view": (
        [
            BUTTON % "Filter",
            "[...document.querySelectorAll('[popover]:popover-open .ui-button')]"
            ".find(b => /Filter/.test(b.textContent)).click()",
            "document.querySelector('[popover]:popover-open .ui-select-trigger').click()",
        ],
        ["[popover]:popover-open .ui-select-trigger", "[popover]:popover-open .ui-option"],
    ),
}


def _showcase(page: str) -> App[Any]:
    from ardor.showcase.app import build_app

    os.environ["SHOWCASE_PAGE"] = page
    return build_app()


def select_kinds(page: Page, slug: str) -> dict[str, Any]:
    """Triggers and options of every kind of select-like control show the pointer and have a hover background."""
    steps, selectors = KINDS[slug]
    page.js(HELPERS)
    for step in steps:
        page.js(f"{{ {step}; }} true")
        time.sleep(0.4)
    found = {}
    for selector in selectors:
        page.until(f"probe({json.dumps(selector)})", timeout=5)
        found[selector] = page.js(f"probe({json.dumps(selector)})")
    bad = {k: v for k, v in found.items() if v["cursor"] != "pointer" or not v["hover"]}
    assert not bad, f"{slug}: {bad}"
    return {"checked": found}


def event_calendar_open(page: Page) -> dict[str, Any]:
    """Clicking an event runs `on_open` (a dialog in the demo); the chip has the pointer and a hover background."""
    page.js(HELPERS)
    page.until("document.querySelector('.ui-evcal-event')")
    seen = page.js("probe('.ui-evcal-event')")
    assert seen["cursor"] == "pointer", seen
    assert seen["hover"], seen
    title = page.js("document.querySelector('.ui-evcal-event .ui-evcal-name').textContent")
    page.js("document.querySelector('.ui-evcal-event').click(); true")
    page.until(f"[...document.querySelectorAll('dialog[open]')].some(d => d.textContent.includes({json.dumps(title)}))")
    return {"title": title}


def event_calendar_more(page: Page) -> dict[str, Any]:
    """ "+N more" opens a popover with the day's events; Esc closes it and the button gets the focus back;
    a chip in it still fires `on_open`."""
    page.js(HELPERS)
    page.until("document.querySelector('.ui-evcal-more')")
    assert page.js("probe('.ui-evcal-more')") == {"cursor": "pointer", "hover": True}
    more = "document.querySelector('.ui-evcal-more')"
    hidden = page.js(f"{more}.textContent.match(/\\d+/)[0]")
    page.js(f"{more}.focus(); {more}.click(); true")
    page.until("document.querySelector('.ui-evcal-pop:popover-open')", timeout=3)
    inside = page.js("document.activeElement.closest('.ui-evcal-pop') !== null")
    chips = page.js("document.querySelectorAll('.ui-evcal-pop .ui-evcal-event').length")
    cell_chips = page.js(f"{more}.closest('.ui-evcal-events').querySelectorAll('.ui-evcal-event').length")
    assert inside, "the focus did not move into the popover"
    assert chips == cell_chips + int(hidden), (chips, cell_chips, hidden)
    assert page.js(f"{more}.getAttribute('aria-expanded')") == "true"
    page.js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); true")
    page.until("!document.querySelector('.ui-evcal-pop:popover-open')", timeout=3)
    assert page.js(f"document.activeElement === {more}")
    page.js(f"{more}.click(); true")
    page.until("document.querySelector('.ui-evcal-pop:popover-open')", timeout=3)
    title = page.js("document.querySelector('.ui-evcal-pop .ui-evcal-name').textContent")
    page.js("document.querySelector('.ui-evcal-pop .ui-evcal-event').click(); true")
    page.until(f"[...document.querySelectorAll('dialog[open]')].some(d => d.textContent.includes({json.dumps(title)}))")
    assert page.js("!document.querySelector('.ui-evcal-pop:popover-open')")
    return {"title": title}


class Rail(State):
    done: str = ""

    def read(self) -> None:
        self.done = "read"


def rail_view(s: Rail):
    menu = DropdownMenu(
        trigger_icon="ellipsis", variant="ghost", size="sm", items=[MenuItem("Mark as read", Rail.read)]
    )
    with Column(width=240):
        with Sidebar(title="Mail"):
            yield NavAction(NavItem("A rather long label that has to be cut before it reaches the action"), menu)
            yield NavItem("Plain")
        yield Text(s.done, key="done")


def row_action(page: Page) -> dict[str, Any]:
    """A NavItem with an action beside it: no horizontal overflow, the action hides until hover or focus, works."""
    page.until("document.querySelector('.ui-nav-row')")
    over = page.js(
        "[...document.querySelectorAll('.ui-sidebar, .ui-sidebar-body, .ui-nav-row')]"
        ".map(e => e.scrollWidth - e.clientWidth)"
    )
    assert all(n <= 0 for n in over), over
    action = ".ui-nav-row > :not(.ui-nav-item)"
    assert page.js(f"getComputedStyle(document.querySelector('{action}')).opacity") == "0"
    page.js(f"document.querySelector('{action} button').focus(); true")
    page.until(f"getComputedStyle(document.querySelector('{action}')).opacity === '1'", timeout=3)
    page.js(f"document.querySelector('{action} button').click(); true")
    page.until("document.querySelector('.ui-menu:popover-open')", timeout=3)
    page.js("document.querySelector('.ui-menu-item').click(); true")
    page.until("document.querySelector('[data-key=done]')?.textContent === 'read'", timeout=5)
    return {}


def row_action_width(page: Page) -> dict[str, Any]:
    """The item of a row with an action is as wide as a plain NavItem: the action does not take room."""
    page.until("document.querySelector('.ui-nav-row')")
    widths = page.js(
        "['.ui-nav-row > .ui-nav-item', '.ui-sidebar-body > .ui-nav-item']"
        ".map(q => document.querySelector(q).getBoundingClientRect().width)"
    )
    assert widths[0] == widths[1], widths
    return {}


class Queue(State):
    sent: str = ""

    def send(self, text: str) -> None:
        self.sent += text + ";"


def queue_view(s: Queue):
    yield ChatInput("", loading=True, queue=True, on_submit=Queue.send, key="in")
    yield Text(s.sent, key="sent")


def queue_send(page: Page) -> dict[str, Any]:
    """With `queue`, a running input shows Stop and Send together; Enter and the Send button both send."""
    page.until("document.querySelector('.ui-chat-send:not([hidden])')")
    assert page.js("document.querySelectorAll('.ui-chat-send:not([hidden])').length") == 2
    page.type(".ui-chat-textarea", "one")
    page.key(".ui-chat-textarea", "Enter")
    page.until("document.querySelector('[data-key=sent]').textContent === 'one;'", timeout=5)
    page.type(".ui-chat-textarea", "two")
    page.js("document.querySelector('.ui-chat-send').click(); true")
    page.until("document.querySelector('[data-key=sent]').textContent === 'one;two;'", timeout=5)
    return {}


class Level(State):
    n: int = 255


def level_view(s: Level):
    yield Number(Level.n, min=1, max=255, key="n")


def number_clamp(page: Page) -> dict[str, Any]:
    """The field shows what Python stored: the clamp on leaving it, and a clamp the page did not make (the echo)."""
    page.type("[data-key=n] input", "500")
    page.js("document.querySelector('[data-key=n] input').dispatchEvent(new Event('change', {bubbles: true})); true")
    page.until("document.querySelector('[data-key=n] input').value === '255'", timeout=5)
    page.js(  # a page that sent 500 as it is: Python clamps to the state it already has and tells the field
        "const i = document.querySelector('[data-key=n] input'); i.value = '500';"
        " UI.emit(Number(document.querySelector('[data-key=n]').dataset.id), 'change', 500); true"
    )
    page.until("document.querySelector('[data-key=n] input').value === '255'", timeout=5)
    return {}


class Caps(State):
    combo: Field = Field("shift+p")
    hits: int = 0

    def hit(self) -> None:
        self.hits += 1


def caps_view(s: Caps):
    yield KeyCapture(s.combo, aria_label="Open", key="cap")
    yield Text(s.combo.value, key="combo")
    yield Text(str(s.hits), key="hits")


def key_capture(page: Page) -> dict[str, Any]:
    """The focused field takes the next combo, keeps it from the app's shortcut; Esc, Backspace and Tab work."""
    page.js("""window.press = (key, opts = {}) => {
      const ev = new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true, ...opts});
      document.querySelector('.ui-keycapture').dispatchEvent(ev);
      return ev.defaultPrevented;
    }; document.querySelector('.ui-keycapture').focus(); true""")
    page.until("document.querySelector('.ui-keycapture').textContent.includes('Press')")
    assert page.js("press('Control', {ctrlKey: true})")  # a modifier alone waits for the key
    assert page.js("press('k', {ctrlKey: true})")
    page.until("document.querySelector('[data-key=combo]').textContent === 'ctrl+k'", timeout=5)
    assert page.js("document.querySelector('[data-key=hits]').textContent") == "0"  # the app's Ctrl+K did not fire
    page.js("document.querySelector('.ui-keycapture').click(); true")
    assert page.js("press('Escape')")
    assert page.js("document.querySelector('[data-key=combo]').textContent") == "ctrl+k"
    page.js("document.querySelector('.ui-keycapture').click(); true")
    assert not page.js("press('Tab')")  # Tab is never taken
    assert page.js("press('Backspace')")
    page.until("document.querySelector('[data-key=combo]').textContent === ''", timeout=5)
    return {}


class Cells(State):
    rows: tuple = ({"id": 1, "name": "Ana"},)


def grid_view(s: Cells):
    yield DataGrid(s.rows, [GridColumn("name", "Name")], key="g")


def grid_text_color(page: Page) -> dict[str, Any]:
    """A grid that cannot be edited at all keeps the normal text colour; muting is for a read-only column."""
    page.until("document.querySelector('.ui-grid-cell')")
    color = page.js("getComputedStyle(document.querySelector('.ui-grid-cell')).color")
    root = page.js("getComputedStyle(document.querySelector('.ui-datagrid')).getPropertyValue('--foreground').trim()")
    assert color == root, (color, root)
    return {}


def flush_view(s: Rail):
    yield Item(title="Plain", key="plain")
    yield Item(title="Flush", variant="flush", key="flush")


def item_flush(page: Page) -> dict[str, Any]:
    """An `Item` with `variant="flush"` has no side padding, a plain one keeps it."""
    page.until("document.querySelector('[data-key=flush]')")
    pad = "getComputedStyle(document.querySelector('[data-key=%s]')).paddingLeft"
    assert page.js(pad % "plain") != "0px"
    assert page.js(pad % "flush") == "0px"
    return {}


def long_menu_view(s: Rail):
    rows = [MenuItem(f"Row {i}", Rail.read) for i in range(60)]
    wide = "Export the whole quarterly report as a spreadsheet file"
    top = [MenuSub("More", rows), MenuItem(wide, Rail.read, shortcut="ctrl+e"), MenuSeparator()]
    yield DropdownMenu("Open", items=[*top, *rows], key="menu")
    yield Text(s.done, key="done")


# The open panel at `index` stays in the window; its last item is reached by scrolling it, not cut by it.
PANEL = """(() => {
  const panel = document.querySelectorAll('.ui-menu:popover-open')[%d];
  const box = panel.getBoundingClientRect(), item = [...panel.querySelectorAll(':scope > .ui-menu-item')].at(-1);
  const heights = [...panel.querySelectorAll(':scope > .ui-menu-item')].map((e) => e.offsetHeight);
  panel.scrollTop = 1e6;
  const at = item.getBoundingClientRect();
  const hit = document.elementFromPoint(at.left + at.width / 2, at.top + at.height / 2);
  const result = {top: box.top, bottom: box.bottom, window: innerHeight, scrolls: panel.scrollTop > 0,
                  hit: item.contains(hit), low: Math.min(...heights), text: item.textContent};
  panel.scrollTop = 0;
  return result;
})()"""


def long_menu(page: Page) -> dict[str, Any]:
    """A menu and a submenu longer than the window stay inside it and scroll to their last item."""
    page.until("document.querySelector('[data-key=menu] button')")
    page.js("document.querySelector('[data-key=menu] button').click(); true")
    page.until("document.querySelector('.ui-menu:popover-open')", timeout=3)
    page.js("document.querySelector('.ui-menu:popover-open .ui-menu-item').click(); true")
    page.until("document.querySelectorAll('.ui-menu:popover-open').length === 2", timeout=3)
    time.sleep(0.4)  # the enter zoom changes the measures
    ends = page.js("""(() => {
      const panel = document.querySelector('.ui-menu:popover-open');
      const text = panel.querySelectorAll(':scope > * > .ui-menu-text')[1];
      const right = (el) => el.getBoundingClientRect().right;
      return [right(panel.querySelector('.ui-menu-shortcut')), right(panel), text.scrollWidth > text.clientWidth,
              panel.scrollWidth - panel.clientWidth];
    })()""")
    assert ends[0] <= ends[1], ends  # a long label is cut, its shortcut is not
    assert ends[2], ends
    assert ends[3] == 0, ends
    for index in (1, 0):
        panel = page.js(PANEL % index)
        assert panel["top"] >= 0, panel
        assert panel["bottom"] <= panel["window"], panel
        assert panel["scrolls"], panel
        assert panel["hit"], panel
        assert panel["low"] >= 24, panel  # the items keep their height
        assert panel["text"] == "Row 59", panel
    return {}


class Refusing(State):
    """An app that says no to every change."""

    calls: int = 0
    docs: int = 12
    tab: str = ""

    def open_doc(self) -> None:
        self.docs, self.tab = self.docs + 12, ""

    def refuse(self, value: Any) -> None:
        self.calls += 1


def refusing_view(s: Refusing):
    no = Refusing.refuse
    yield Select("a", [("a", "Alpha"), ("b", "Beta")], on_change=no, key="select")
    yield Combobox("a", [("a", "Alpha"), ("b", "Beta")], on_change=no, allow_create=True, key="combobox")
    yield DatePicker("2026-12-01", on_change=no, key="date")
    yield Checkbox(False, "Mixed", indeterminate=True, on_change=no, key="checkbox")
    yield Checkbox(True, "Some", indeterminate=True, on_change=no, key="some")
    yield Switch(True, on_change=no, key="switch")
    yield Slider(5, on_change=no, key="slider")
    yield Input("80", on_change=no, key="input")
    yield Number(80, on_change=no, key="number")
    yield Input("", on_change=no, key="search", type="search", clearable=True)
    yield Tabs(value="t0", tabs=[(f"t{i}", f"Tab {i}") for i in range(3)], on_change=no, key="tabs")
    yield Text(str(s.calls), key="calls")


def _calls(page: Page, count: int) -> None:
    page.until(f"document.querySelector('[data-key=calls]').textContent === '{count}'", timeout=5)


def refused(page: Page) -> dict[str, Any]:
    """Every control goes back to the value of the app; a field being typed in waits until the person leaves it."""
    for n, key in enumerate(("select", "combobox"), 1):
        page.js(f"document.querySelector('[data-key={key}] [role=combobox]').click(); true")
        page.until("[...document.querySelectorAll('[role=option]')].some((o) => o.textContent.trim() === 'Beta')")
        page.js(
            "[...document.querySelectorAll('[role=option]')].filter((o) => o.textContent.trim() === 'Beta').at(-1)"
            ".dispatchEvent(new MouseEvent('click', {bubbles: true})); true"
        )
        _calls(page, n)
        shown = f"(() => {{ const e = document.querySelector('[data-key={key}] [role=combobox]');"
        page.until(f"{shown} return (e.value || e.textContent).includes('Alpha'); }})()")
    page.js("document.querySelector('[data-key=checkbox] input').click(); true")
    page.until("document.querySelector('[data-key=checkbox] input').indeterminate")
    page.js("document.querySelector('[data-key=some] input').click(); true")
    page.until(
        "(() => { const i = document.querySelector('[data-key=some] input'); return i.indeterminate && i.checked; })()"
    )
    page.js("document.querySelector('[data-key=switch] [role=switch]').click(); true")
    _calls(page, 5)
    page.until("document.querySelector('[data-key=switch] [role=switch]').getAttribute('aria-checked') !== 'false'")
    page.type("[data-key=slider] input", "9")
    page.until("document.querySelector('[data-key=slider] input').value === '5'")
    for key, before in (("input", 6), ("number", 7)):
        page.js(f"document.querySelector('[data-key={key}] input').focus(); true")
        page.type(f"[data-key={key}] input", "4")
        _calls(page, before + 1)
        time.sleep(0.2)
        assert page.js(f"document.querySelector('[data-key={key}] input').value") == "4"  # still typing
        page.js(f"document.querySelector('[data-key={key}] input').blur(); true")
        page.until(f"document.querySelector('[data-key={key}] input').value === '80'")
    page.type("[data-key=search] input", "abc")
    _calls(page, 9)
    page.js("document.querySelector('[data-key=search] input').blur(); true")
    page.js("document.querySelectorAll('[data-key=tabs] [role=tab]')[1].click(); true")
    _calls(page, 10)
    assert page.js("document.querySelector('[data-key=search] input').value") == "abc"  # the app keeps no text
    assert page.js("document.querySelector('[data-key=tabs] [aria-selected=true]').textContent") == "Tab 0"
    return {}


def pieces_view(s: Refusing):
    many = [(f"t{i}", f"A longer tab {i}") for i in range(s.docs)]
    yield Tabs(
        value=s.tab or f"t{s.docs - 1}",
        variant="line",
        tabs=many,
        on_change=lambda s, tab: setattr(s, "tab", tab),
        key="tabs",
    )
    yield Tabs(value="t0", variant="line", tabs=[("t0", "One"), ("t1", "Two")], on_change=no_op, key="few")
    yield Tabs(value="t0", tabs=[("t0", "One"), ("t1", "Two")], on_change=no_op, key="pill")
    yield Button("New", on_click=Refusing.open_doc, key="new")
    yield Input("text", type="search", clearable=True, on_change=no_op, key="search")
    yield BlockEditor((Block("a", "paragraph", "one"),), readonly=True, key="read")
    yield BlockEditor((Block("b", "paragraph", "one"),), on_change=no_op, key="write")


def no_op(s: Refusing, value: Any) -> None:
    pass


def pieces(page: Page) -> dict[str, Any]:
    """Line tabs scroll inside their width with the underline whole; one × in a search; no empty line to read."""
    page.until("document.querySelector('[data-key=tabs] .ui-tablist').scrollLeft > 0")  # the active tab is in view
    got = page.js("""(() => {
      const box = (el) => el.getBoundingClientRect();
      // the browser's own × : no script can read its style, so the rule that hides it must match this field
      const button = '::-webkit-search-cancel-button';
      const walk = (rules) => rules.some((r) => r.cssRules?.length ? walk([...r.cssRules])
        : r.selectorText?.endsWith(button) && r.style.display === 'none'
          && search.matches(r.selectorText.replace(button, '')));
      const search = document.querySelector('[data-key=search] input');
      const list = document.querySelector('[data-key=tabs] .ui-tablist');
      const tab = list.querySelector('[aria-selected=true]');
      const few = document.querySelector('[data-key=few] .ui-tablist');
      const tail = (key) => document.querySelector(`[data-key=${key}] .ui-blocks-tail`).offsetHeight;
      return {right: box(list).right, window: innerWidth, tab: box(tab).right,
              line: box(tab).bottom - 1 + 5 <= box(list).bottom + 1, wide: document.documentElement.scrollWidth,
              up: few.scrollHeight - few.clientHeight,
              native: walk([...document.styleSheets].flatMap((sheet) => [...sheet.cssRules])),
              read: tail('read'), write: tail('write')};
    })()""")
    assert got["right"] <= got["window"], got
    assert got["wide"] <= got["window"], got
    assert got["tab"] <= got["right"] + 1, got
    assert got["line"], got
    assert got["up"] == 0, got
    spots = [("few", 0, 0), ("few", 1, 0), *(("tabs", -1, step / 10) for step in range(10))]
    for key, at, extra in spots:  # the focus ring, 3px around the tab, fits in the list whatever the width of the tabs
        room = page.js(f"""(() => {{
          const list = document.querySelector('[data-key={key}] .ui-tablist');
          const tab = [...list.querySelectorAll('[role=tab]')].at({at});
          document.activeElement.blur();
          tab.style.paddingRight = `calc(0.5rem + {extra}px)`;
          list.scrollLeft = 0;
          tab.focus();
          const [box, own] = [list.getBoundingClientRect(), tab.getBoundingClientRect()];
          const root = list.parentElement.getBoundingClientRect();
          return {{ring: [own.top - box.top, own.left - box.left, box.right - own.right, box.bottom - own.bottom],
                  place: [own.top - root.top, root.right - box.right]}};
        }})()""")
        assert min(room["ring"]) >= 3, (key, at, extra, room)
        assert room["place"][0] == 0, (key, at, room)  # the tabs stay at the top of their place
        assert room["place"][1] >= 0, (key, at, room)  # and the list ends inside it
    for at in range(8, 12):  # a tab in the middle, chosen while the list shows its start, comes in with its ring
        tab = f"document.querySelectorAll('[data-key=tabs] [role=tab]')[{at}]"
        page.js(f"{tab}.parentElement.scrollLeft = 0; {tab}.click(); true")
        page.until(f"""(() => {{
          const [box, own] = [{tab}.parentElement.getBoundingClientRect(), {tab}.getBoundingClientRect()];
          const chosen = {tab}.getAttribute('aria-selected') === 'true';
          return chosen && Math.min(own.left - box.left, box.right - own.right) >= 3;
        }})()""")
    was_dark = page.js("document.documentElement.classList.contains('dark')")
    for dark in ("false", "true"):  # the active tab, where the focus enters the list, shows the same ring as the others
        page.js(f"document.documentElement.classList.toggle('dark', {dark}); true")
        for key in ("few", "pill"):
            looks = [
                f"""(() => {{
              const tab = document.querySelectorAll('[data-key={key}] [role=tab]')[{at}];
              if (document.activeElement !== tab) tab.focus();
              tab.getAnimations().forEach((a) => a.finish());
              const look = getComputedStyle(tab);
              return [look.boxShadow, look.borderTopColor];
            }})()"""
                for at in (1, 0)
            ]
            other, active = page.js(looks[0]), page.js(looks[1])
            assert "3px" in other[0], (key, dark, other)
            assert active == other, (key, dark, active, other)
    page.js(f"document.documentElement.classList.toggle('dark', {json.dumps(was_dark)}); true")
    assert got["native"], got
    assert got["read"] == 0, got
    assert got["write"] > 0, got
    page.js("document.querySelector('[data-key=new] button, button[data-key=new]').click(); true")
    page.until("""(() => {  // a tab added and chosen by one handler comes into view
      const list = document.querySelector('[data-key=tabs] .ui-tablist');
      const tab = list.querySelector('[aria-selected=true]');
      const [box, at] = [list.getBoundingClientRect(), tab.getBoundingClientRect()];
      return tab.textContent === 'A longer tab 23' && at.right <= box.right + 1 && at.left >= box.left;
    })()""")
    return {}


def _hubs(hubs: int, leaves: int) -> list[tuple[int, int]]:
    """`hubs` nodes, each linked to all of the `leaves`, which come after them."""
    return [(hub, hubs + leaf) for hub in range(hubs) for leaf in range(leaves)]


# name: number of nodes and edges
LAYOUTS = {
    "hub": (151, _hubs(1, 150)),
    "two hubs": (152, _hubs(2, 150)),
    "dense": (100, _hubs(50, 50)),
    "chain": (500, [(n, n + 1) for n in range(499)]),
}


def hubs_view(s: Rail):
    nodes = [GraphNode(str(n), f"Page {n}") for n in range(152)]
    yield Graph(nodes, [(str(a), str(b)) for a, b in _hubs(2, 150)], key="graph")


def graph_hubs(page: Page) -> dict[str, Any]:
    """The layout settles near the center when a node has many edges, and the window keeps drawing."""
    far = {}
    for name, (nodes, edges) in LAYOUTS.items():
        far[name] = page.js(f"""(() => {{
          const sim = UI.graph.create({nodes}, {json.dumps(edges)});
          let far = 0;
          for (let hot = true; hot && far < 1000;) {{
            hot = UI.graph.step(sim);
            far = Math.max(far, ...sim.x.map(Math.abs), ...sim.y.map(Math.abs));
          }}
          return far;
        }})()""")
    assert all(px is not None and px < 1000 for px in far.values()), far
    page.until(  # the heat, not a flag of the frames: with reduced motion it settles before the first one
        "[...document.querySelectorAll('.ui-graph, .ui-graph *')].some((e) => e._sim?.alpha <= UI.graph.min)",
        timeout=20,
    )
    return {"far": far}


class Panels(State):
    look: Literal["default", "line", "icons"] = "icons"

    def swap(self) -> None:
        self.look = "line"


def panels_view(s: Panels):
    tabs = [("a", "Search", {"icon": "search"}), ("b", "Library", {"icon": "book-open"})]
    yield Tabs(tabs=tabs, variant=s.look, key="tabs")  # no value: no tab is selected
    yield Whiteboard([Shape("a", "rect", 0, 0, 10, 10, hidden=True)], key="hidden")
    yield Whiteboard([], key="blank")
    yield Button("swap", on_click=Panels.swap, key="swap")


def icon_panels(page: Page) -> dict[str, Any]:
    """Changing the variant keeps the focus on a tab; a board with only hidden shapes is not empty."""
    hint = "document.querySelector('[data-key=%s] .ui-wb-empty').hidden"
    assert [page.js(hint % "hidden"), page.js(hint % "blank")] == [True, False]
    page.js("document.querySelector('[role=tab]').focus(); document.querySelector('[data-key=swap]').click(); true")
    page.until("document.querySelector('.ui-tabs.line')", timeout=5)
    assert page.js("document.activeElement.getAttribute('role')") == "tab"
    return {}


class Dock(State):
    shown: bool = True
    pinned: bool = True


def dock_view(s: Dock):
    with Row():
        yield Text(f"{s.shown} {s.pinned}", key="py")
        yield SidePanel(Text("x"), open=Dock.shown, pinned=Dock.pinned, side="right", key="side")


def gaps_view(s: Dock):
    with Column(width=60):
        yield Button(icon="plus", tooltip="Add one", key="tip")
        yield BarChart((("North", 420),))
        yield DropdownMenu("Account", items=[MenuItem("Out")], key="menu")
        with Sortable(key="queue", on_move=lambda s, move: None, grip="hover"):
            yield NavItem("First", key="a")


def look_gaps(page: Page) -> dict[str, Any]:
    """`tooltip=` shows the page's bubble, a stretched menu takes its button along and a hover grip takes no room."""
    tip = "document.querySelector('[data-key=tip]')"
    page.js(tip + ".dispatchEvent(new PointerEvent('pointerover', {bubbles: true})); true")
    page.until("document.querySelector('.ui-tip-page:popover-open')?.textContent === 'Add one'", timeout=5)
    page.until(f"!{tip}.title && {tip}.getAttribute('aria-label') === 'Add one'", timeout=5)
    width = "document.querySelector('[data-key=menu]{}').getBoundingClientRect().width"
    page.until(f"{width.format(' > button')} === {width.format('')}", timeout=5)
    row = "document.querySelector('.ui-sort.hover-grip > .ui-sort-row')"
    page.until(f"getComputedStyle({row}.querySelector('.ui-sort-grip')).opacity === '0'", timeout=5)
    page.until(f"{row}.querySelector('.ui-sort-body').offsetWidth === {row}.offsetWidth", timeout=5)
    over = "new PointerEvent('pointerover', {bubbles: true})"
    page.js(f"document.querySelector('.ui-chart [data-tip]').dispatchEvent({over}); true")
    time.sleep(0.6)  # past the delay: a chart mark has its own box, the page bubble stays closed
    page.until("!document.querySelector('.ui-tip-page:popover-open')", timeout=1)
    return {}


def page_width(page: Page) -> dict[str, Any]:
    """A compact page lines its children up on one column, inside a `lazy` too, and a badge stays at its left."""
    left = "Math.round(document.querySelector('[data-key={}]').getBoundingClientRect().left)"
    wide = "Math.round(document.querySelector('[data-key={}]').getBoundingClientRect().width)"
    page.until(f"{wide.format('card')} === 640", timeout=5)
    page.until(f"{left.format('badge')} === {left.format('card')}", timeout=5)
    page.until(f"{wide.format('late')} === 640 && {left.format('late')} === {left.format('card')}", timeout=5)
    page.until(f"{wide.format('table')} === 640 && {wide.format('grid')} === 640", timeout=5)
    page.until(f"{wide.format('menu')} === 640 && {left.format('menu')} === {left.format('card')}", timeout=5)
    page.until(f"{wide.format('full')} === 640 && {wide.format('sized')} === 640", timeout=5)
    page.until(f"{wide.format('narrowest')} === 300 && {wide.format('wider')} === 640", timeout=5)
    switch = "Math.round(document.querySelector('.ui-switch-row').getBoundingClientRect().width)"
    page.until(f"{switch} === 640", timeout=5)
    box = "document.querySelector('.ui-page')"
    page.until(f"{box}.scrollWidth === {box}.clientWidth", timeout=5)
    default = "[...document.querySelectorAll('.page_width > .ui-look-option')].find(o => o.textContent === 'Default')"
    page.js(box + ".style.width = '420px'; true")
    page.until(f"{box}.scrollWidth === {box}.clientWidth", timeout=5)
    page.js(box + ".style.width = ''; true")
    page.js(default + ".click(); true")
    page.until("getComputedStyle(document.querySelector('[data-key=slides]')).marginLeft === '48px'", timeout=5)
    return {}


def side_panel(page: Page) -> dict[str, Any]:
    """The pin floats the panel over the page and the close button hides it; Python hears both."""
    panel = "document.querySelector('[data-key=side]')"
    page.js(panel + ".querySelector('[aria-pressed]').click(); true")
    page.until(f"{panel}.classList.contains('floating') && {panel}.style.marginLeft.startsWith('-')", timeout=5)
    page.js(panel + ".querySelector('[aria-label*=Close]').click(); true")
    page.until(f"{panel}.hidden && document.querySelector('[data-key=py]').textContent === 'False False'", timeout=5)
    return {}


class FloatChat(State):
    shown: bool = False
    reply: str = ""
    behind: int = 0

    def toggle(self) -> None:
        self.shown = not self.shown

    def bump(self) -> None:
        self.behind += 1


def float_chat_view(s: FloatChat):
    yield Button("Behind", on_click=FloatChat.bump, key="behind")
    yield Text(f"{s.behind} {s.reply}", key="mirror")
    yield Fab("message-circle", "Chat", key="fab", on_click=FloatChat.toggle)
    with FloatingPanel(title="Chat", open=FloatChat.shown, anchor="fab", key="panel"):
        yield Input(FloatChat.reply, key="reply")


def floating_panel(page: Page) -> dict[str, Any]:
    """Opens beside the Fab, leaves the page usable, keeps the draft on close, moves by keyboard inside the window."""
    fab = "document.querySelector('[data-key=fab]')"
    panel = "document.querySelector('.ui-floating-panel')"
    handle = "document.querySelector('.ui-floating-handle')"
    page.js(f"{fab}.click(); true")
    page.until(f"{panel}.matches(':popover-open')", timeout=5)
    assert page.js("document.activeElement.closest('.ui-floating-panel') !== null")
    assert page.js(f"{fab}.getAttribute('aria-expanded')") == "true"
    page.js("document.querySelector('[data-key=behind]').click(); true")  # the page behind stays usable
    page.until("document.querySelector('[data-key=mirror]').textContent.startsWith('1 ')", timeout=5)
    page.type("[data-key=reply] input", "An unfinished reply")
    page.js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); true")
    page.until(f"!{panel}.matches(':popover-open') && document.activeElement === {fab}", timeout=5)
    page.until("document.querySelector('[data-key=mirror]').textContent === '1 An unfinished reply'", timeout=5)
    page.js(f"{fab}.click(); true")
    page.until(f"{panel}.matches(':popover-open')", timeout=5)
    assert page.js("document.querySelector('[data-key=reply] input').value") == "An unfinished reply"
    assert page.js("document.querySelectorAll('.ui-floating-grip circle').length") == 6
    # Esc from a Dialog inside the panel belongs to the dialog
    page.js(f"""(() => {{ const d = document.createElement('dialog');
      {panel}.querySelector('.ui-floating-body').append(d);
      d.dispatchEvent(new KeyboardEvent('keydown', {{key: 'Escape', bubbles: true}})); d.remove(); }})(); true""")
    assert page.js(f"{panel}.matches(':popover-open')")
    page.js(f"{handle}.focus(); true")
    left = page.js(f"{panel}.getBoundingClientRect().left")
    page.js(f"{handle}.dispatchEvent(new KeyboardEvent('keydown', {{key: 'ArrowRight', bubbles: true}})); true")
    assert page.js(f"{panel}.getBoundingClientRect().left") > left
    page.js(f"""(() => {{
      for (const key of ['ArrowLeft', 'ArrowUp'])
        for (let i = 0; i < 300; i++) {handle}.dispatchEvent(new KeyboardEvent('keydown', {{key, bubbles: true}}));
    }})(); true""")
    box = page.js(f"""(() => {{ const r = {panel}.getBoundingClientRect();
      return {{left: r.left, top: r.top, right: r.right, bottom: r.bottom, w: innerWidth, h: innerHeight}}; }})()""")
    assert box["left"] >= 8, box
    assert box["top"] >= 8, box
    assert box["right"] <= box["w"] - 8, box
    assert box["bottom"] <= box["h"] - 8, box
    page.js(f"{panel}.querySelector('.ui-modal-close').click(); true")
    page.until(f"!{panel}.matches(':popover-open') && {fab}.getAttribute('aria-expanded') === 'false'", timeout=5)
    return {}


class Picker(State):
    model: str = "big"


def picker_view(s: Picker):
    yield Combobox(Picker.model, [("big", "big model"), ("small", "small model")], key="combo")
    yield Text(s.model, key="model")


def combobox_click_selects_label(page: Page) -> dict[str, Any]:
    """A mouse click selects the label, so typing starts a new search; picking an option selects its label too."""
    inp = "document.querySelector('[data-key=combo] input')"
    opts = "document.querySelectorAll('[data-key=combo] .ui-option')"
    page.until(inp)
    assert page.js(f"{inp}.value") == "big model"
    page.js(f"""(() => {{
      const el = {inp};
      el.focus();
      el.setSelectionRange(1, 1);  // the caret the mouseup leaves in the label
      el.dispatchEvent(new MouseEvent('click', {{bubbles: true}}));
    }})(); true""")
    page.until(f"{opts}.length === 2", timeout=5)
    assert page.js(f"[{inp}.selectionStart, {inp}.selectionEnd]") == [0, len("big model")]
    assert page.js("document.execCommand('insertText', false, 'small')")
    page.until(f"{opts}.length === 1 && {opts}[0].textContent.includes('small model')", timeout=5)
    assert page.js(f"{inp}.value") == "small"
    page.js(f"{opts}[0].dispatchEvent(new MouseEvent('click', {{bubbles: true}})); true")
    page.until("document.querySelector('[data-key=model]').textContent === 'small'", timeout=5)
    page.until("document.querySelector('[data-key=combo] .ui-select-popup').hidden", timeout=5)
    assert page.js(f"[{inp}.value, {inp}.selectionStart, {inp}.selectionEnd]") == ["small model", 0, len("small model")]
    assert page.js("document.execCommand('insertText', false, 'b')")  # replaces the label, opens a new search
    page.until(f"{opts}.length === 1 && {opts}[0].textContent.includes('big model')", timeout=5)
    assert page.js(f"{inp}.value") == "b"
    return {}


class Collapsed(State):
    collapsed: bool = False
    space: str = "books"


def collapsed_view(s: Collapsed):
    with Row(height=520, width=760, align="start"):
        with Sidebar(title="Library", subtitle="v1", icon="book-open", collapsed=s.collapsed, key="bar"):
            with SidebarGroup("Space", key="wide-group"):
                yield Select(s.space, [("books", "Books"), ("work", "Work")], key="space")
                yield NavItem("Catalog", icon="inbox", key="wide-nav")
                yield NavAction(
                    NavItem("Requests", icon="bell"),
                    Button("", icon="ellipsis", variant="ghost", size="sm", tooltip="More"),
                    key="wide-action",
                )
                yield lazy(
                    lambda: [
                        NavItem("Loans", icon="bookmark", key="group-frag-nav"),
                        Text("Hidden group fragment", key="group-frag-text"),
                    ],
                    key="group-frag",
                )
            with SidebarGroup(
                "Switch",
                collapsed=(
                    NavItem("Books", icon="book-open", key="rail-books"),
                    NavItem("Work", icon="briefcase", key="rail-work"),
                ),
                key="rail-group",
            ):
                yield Input("", type="search", placeholder="Search", key="search")
            with SidebarFooter(key="foot"):
                yield NavItem("Settings", icon="settings", key="foot-nav")
                yield Button("", icon="plus", variant="ghost", size="sm", tooltip="Add", key="foot-add")
                yield SidebarTrigger(Collapsed.collapsed, key="foot-trigger")
                yield Avatar(name="Ada Lovelace", key="foot-avatar")
                yield Text("Status card", key="foot-text")
            yield lazy(
                lambda: [
                    NavItem("Help", icon="circle-help", key="body-frag-nav"),
                    Text("Hidden body fragment", key="body-frag-text"),
                    lazy(lambda: [NavItem("About", icon="info", key="nested-frag-nav")], key="nested-frag"),
                ],
                key="body-frag",
            )
        with Column(gap=2):
            yield SidebarTrigger(Collapsed.collapsed, key="header-trigger")
            yield Text(str(s.collapsed), key="state")


def sidebar_collapsed_children(page: Page) -> dict[str, Any]:
    """Collapsed, a sidebar hides wide group content, shows the group's rail icons and keeps compact footer controls."""
    page.until("document.querySelector('[data-key=bar]')")
    window = """(key) => {
      const el = document.querySelector(`[data-key=${key}]`);
      const box = el?.getBoundingClientRect();
      return !!box && box.width > 0 && box.height > 0 && getComputedStyle(el).display !== 'none';
    }"""
    page.js(f"window.shown = {window}; true")

    def seen(key: str) -> bool:
        return page.js(f"shown({json.dumps(key)})")

    assert [seen(k) for k in ("space", "wide-nav", "wide-action", "search", "foot-text")] == [True] * 5
    assert [
        seen(k) for k in ("group-frag-nav", "group-frag-text", "body-frag-nav", "body-frag-text", "nested-frag-nav")
    ] == [True] * 5
    assert not seen("rail-books")
    assert not seen("rail-work")
    page.click("[data-key=header-trigger]")
    page.until("document.querySelector('[data-key=bar]').classList.contains('collapsed')", timeout=5)
    page.until("document.querySelector('[data-key=state]').textContent === 'True'", timeout=5)
    page.until("Math.round(document.querySelector('[data-key=bar]').getBoundingClientRect().width) === 48", timeout=5)
    assert [seen(k) for k in ("space", "search", "foot-text", "group-frag-text", "body-frag-text")] == [False] * 5
    assert [
        seen(k)
        for k in (
            "wide-nav",
            "wide-action",
            "rail-books",
            "rail-work",
            "group-frag-nav",
            "body-frag-nav",
            "nested-frag-nav",
        )
    ] == [True] * 7
    assert [seen(k) for k in ("foot-nav", "foot-add", "foot-trigger", "foot-avatar")] == [True] * 4
    bar = "document.querySelector('[data-key=bar]')"
    assert page.js("document.querySelector('.ui-sidebar-title').getBoundingClientRect().width") == 0
    assert page.js("document.querySelector('.ui-sidebar-logo').getBoundingClientRect().width") > 0
    inside = page.js(f"""(() => {{
      const outer = {bar}.getBoundingClientRect();
      const keys = ['wide-nav', 'wide-action', 'rail-books', 'rail-work',
                    'foot-nav', 'foot-add', 'foot-trigger', 'foot-avatar',
                    'group-frag-nav', 'body-frag-nav', 'nested-frag-nav'];
      return keys.map((key) => {{
        const el = document.querySelector(`[data-key=${{key}}]`);
        const box = el.getBoundingClientRect();
        const center = Math.abs((box.left + box.right - outer.left - outer.right) / 2);
        return [key, box.width, center, box.left >= outer.left && box.right <= outer.right, el.dataset.label || ''];
      }});
    }})()""")
    for name, width, center, fits, _ in inside:
        assert width <= 32, (name, width)
        assert center <= 1, (name, center)  # centered in the 3rem rail
        assert fits, name  # not overflowing it
    labels = {row[0]: row[4] for row in inside}
    assert labels["rail-books"] == "Books"
    assert labels["rail-work"] == "Work"
    page.js("document.querySelector('[data-key=rail-books]').focus(); true")
    page.until(
        "getComputedStyle(document.querySelector('[data-key=rail-books]'), '::after').content.includes('Books')",
        timeout=3,
    )
    page.js("document.activeElement.blur(); true")
    page.click("[data-key=header-trigger]")
    page.until("document.querySelector('[data-key=state]').textContent === 'False'", timeout=5)
    page.until("!document.querySelector('[data-key=bar]').classList.contains('collapsed')", timeout=5)
    assert [seen(k) for k in ("space", "search", "foot-text", "group-frag-text", "body-frag-text")] == [True] * 5
    assert not seen("rail-books")
    assert not seen("rail-work")
    return {}


class Narrow(State):
    look: Look = Look(width="compact")


def narrow_view(s):
    with PageBox():
        yield Card("Summary", key="card")
        yield Badge("new", key="badge")
        yield Table([{"name": "app.py"}], [TableColumn("name", "Name")], key="table")
        yield DataGrid([{"id": "1", "name": "app.py"}], [GridColumn("name", "Name")], key="grid")
        yield Carousel(Card("One"), key="slides")
        yield Switch(True, "Sync", description="Every hour", key="switch")
        yield Card("Full", width="100%", key="full")
        yield Column(Card("x"), max_width=300, key="narrowest")
        yield Column(Card("x"), max_width="80rem", key="wider")
        yield Table([{"name": "app.py"}], [TableColumn("name", "Name")], width="60rem", key="sized")
        with ContextMenu(items=[MenuItem("Copy")]):
            yield Card("Menu", key="menu")
        yield lazy(lambda: [Card("Later", key="late"), Card("Last")], key="more")
        yield Appearance(Narrow.look, width="20rem")


APPS: dict[str, Callable[[], App[Any]]] = {
    "refusing": lambda: App(Refusing(), refusing_view),
    "pieces": lambda: App(Refusing(), pieces_view),
    "hubs": lambda: App(Rail(), hubs_view),
    "event-calendar": lambda: _showcase("event-calendar"),
    "rail": lambda: App(Rail(), rail_view),
    "queue": lambda: App(Queue(), queue_view),
    "level": lambda: App(Level(), level_view),
    "caps": lambda: App(Caps(), caps_view, keys={"ctrl+k": Caps.hit}),
    "flush": lambda: App(Rail(), flush_view),
    "long-menu": lambda: App(Rail(), long_menu_view),
    "cells": lambda: App(Cells(), grid_view),
    "panels": lambda: App(Panels(), panels_view),
    "dock": lambda: App(Dock(), dock_view),
    "gaps": lambda: App(Dock(), gaps_view),
    "float-chat": lambda: App(FloatChat(), float_chat_view),
    "narrow": lambda: App(Narrow(), narrow_view),
    "picker": lambda: App(Picker(), picker_view),
    "collapsed": lambda: App(Collapsed(), collapsed_view),
    **{slug: (lambda slug=slug: _showcase(slug)) for slug in KINDS},
}
SCENARIOS: dict[str, tuple[str, Callable[[Page], dict[str, Any]]]] = {
    "event-calendar-open": ("event-calendar", event_calendar_open),
    "event-calendar-more": ("event-calendar", event_calendar_more),
    "row-action": ("rail", row_action),
    "row-action-width": ("rail", row_action_width),
    "queue-send": ("queue", queue_send),
    "number-clamp": ("level", number_clamp),
    "refused": ("refusing", refused),
    "pieces": ("pieces", pieces),
    "graph-hubs": ("hubs", graph_hubs),
    "key-capture": ("caps", key_capture),
    "grid-text-color": ("cells", grid_text_color),
    "item-flush": ("flush", item_flush),
    "icon-panels": ("panels", icon_panels),
    "side-panel": ("dock", side_panel),
    "floating-panel": ("float-chat", floating_panel),
    "look-gaps": ("gaps", look_gaps),
    "page-width": ("narrow", page_width),
    "long-menu": ("long-menu", long_menu),
    "combobox-click-selects-label": ("picker", combobox_click_selects_label),
    "sidebar-collapsed-children": ("collapsed", sidebar_collapsed_children),
    **{f"select-{slug}": (slug, lambda page, slug=slug: select_kinds(page, slug)) for slug in KINDS},
}


def run_scenario(name: str) -> dict[str, Any]:
    result: dict[str, Any] = {"scenario": name}
    app_name, scenario = SCENARIOS[name]

    def drive(transport: NativeTransport) -> None:
        try:
            page = Page(transport)
            page.until("document.querySelectorAll('[data-id]').length > 1", timeout=20)
            result.update(scenario(page), ok=True)
        except Exception as exc:  # the report goes back for the test to show
            result.update(ok=False, error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc(limit=3))
        finally:
            transport.close()

    run_native(APPS[app_name](), driver=drive, headless=not os.environ.get("ARDOR_SHOW"))
    return result


def child(name: str, queue: Any) -> None:
    """Runs in a process of its own (Qt wants one window system per process) and sends the result back."""
    queue.put(run_scenario(name))


if __name__ == "__main__":
    print(json.dumps(run_scenario(sys.argv[1]), ensure_ascii=False))
