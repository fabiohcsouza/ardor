# Architecture

How the parts fit, from the click to the DOM change.

State, logic and diff stay in Python. The WebView only draws: it gets the tree once, then only the
patches, and sends events back. Only JSON passes between the two, and switching mode (native window or browser)
means switching the transport.

```mermaid
flowchart TB
  subgraph py["Python process"]
    direction LR
    session["Session<br/>queue, one event at a time"] --> handler["handler<br/>on the State draft"]
    handler --> state["new State<br/>frozen"] --> view["view(state)<br/>yield and with"]
    view --> diff["diff by key<br/>tree.py"]
  end
  subgraph tr["Transport: JSON only"]
    direction LR
    native["native: pywebview<br/>js_api + evaluate_js, no port"]
    web["--web: stdlib only<br/>SSE + POST, 127.0.0.1 + token"]
  end
  subgraph wv["WebView"]
    direction LR
    core["renderer.js<br/>mounts and applies patches"] --> kinds["kinds/<br/>one file or folder per group"]
    kinds -.-> css["ardor.css<br/>theme variables"]
  end
  py -- "mount and patch" --> tr
  tr -- "mount and patch" --> wv
  wv -- "ready, event, rows" --> tr
  tr -- "ready, event, rows" --> py
```

The life of an event, from the click to the DOM change:

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant JS as renderer.js
  participant T as Transport
  participant S as Session
  participant H as Handler
  U->>JS: click
  JS->>T: event(id, click, data)
  T->>S: enters the queue, one event at a time
  S->>H: calls the handler on a State draft
  H-->>S: finishes, or raises and the draft is discarded
  S->>S: freezes the State, runs the view, diffs against the previous tree
  S->>T: one batch of patches and effects
  T->>JS: UI.receive(batch)
  JS->>U: DOM updated
```

| Part       | Where                   | What it does                                                                                                                         |
| ---------- | ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| State      | `state.py`              | frozen `State`, draft per event, `Field`, `Switch(Dash.dark)` binding                                                                |
| Tree       | `tree.py`               | `Node`, building with `yield`/`with`, `lazy()`, diff by key that produces the patches                                                |
| Session    | `session/`              | event queue, handlers (sync and `async`), timers, `background()`                                                                     |
| Effects    | `effects/`              | `toast`, `confirm`, `open_file`... found through the current event in a `ContextVar`                                                 |
| App        | `app.py`                | `App`, `Menu`, `JsComponent`, `run()` and the flags `--web`, `--dev`, `--smoke`, `--headless`, `--screenshot`                        |
| Transports | `transport/`            | `native.py` (pywebview, no port), `web.py` (stdlib, SSE + POST) and `phone.py` (`web.py` inside an Android app)                      |
| Components | `components/`           | one Python file per group, a folder when a group has several; each component has a pair in `frontend/src/kinds/` and `frontend/css/` |
| Renderer   | `frontend/` → `static/` | JS and CSS without a framework; `tools/build.py` joins the files, no Node                                                            |
| Tests      | `testing.py`            | `Tester`: the whole app without a window, with a fake transport                                                                      |

**Protocol.** The first message is `mount`, with the whole tree; after that only `patch` batches. The tree
patches are `set` (changes a prop), `insert`, `remove`, `order` (reorders keyed children) and `replace` (the type
changed). Effects go in the same batch: `toast`, `dialog`, `theme`, `focus`, `scroll`, `copy`. From JS to
Python there are three calls: `ready`, `event` (no reply, the change comes back as a patch) and `rows`, the only
one that replies, with a slice of a virtual table.

**Threads.** Events are handled one at a time on a thread of their own (`ardor-worker`), in the order they
arrive. `async def` handlers run on a separate `asyncio` loop and write the state at each `await`.
`background()` uses a pool of threads (`App(workers=4)`); the file dialogs have their own.
`App.post(handler, value)` queues a handler from any other thread or loop. The result of any of them comes back
through the same queue, so the state is never written by two threads at once.
