// Replays a recorded demo in place of the Python process. `frame.html?<demo>` loads `demos/<demo>.js`, which sets
// `window.ARDOR_TAKE`: every state and what each click does. `window.ARDOR_CONFIG` is what every demo mounts with.
// The page keeps its own node ids and gets patches worked out from the two trees, so any path to a state is valid.
(() => {
  let TAKE = null;
  const NODE = { KIND: 0, PROPS: 1, ON: 2, KEY: 3, KIDS: 4, ROWS: 5 };
  const ANY = "*";
  const note = document.getElementById("replay-note");
  let ids = 0;
  let place = 0;
  let tree = null;

  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const copy = (value) => (value === undefined ? undefined : structuredClone(value));

  // ---------------------------------------------------------------- trees

  /** The tree with root `n`, without ids: `diff` gives each node the id of the one it matches, or a new one. */
  const grow = (n) => {
    const node = TAKE.nodes[n];
    return { n, id: 0, kind: node[NODE.KIND], key: node[NODE.KEY], props: node[NODE.PROPS], kids: node[NODE.KIDS].map(grow) };
  };
  const number = (node) => {
    node.id = ++ids;
    node.kids.forEach(number);
    return node;
  };
  const walk = (node, out = []) => {
    out.push(node);
    for (const kid of node.kids) walk(kid, out);
    return out;
  };
  const wire = (node) => {
    const out = { id: node.id, t: node.kind, p: copy(node.props), on: TAKE.nodes[node.n][NODE.ON] };
    if (node.kids.length) out.c = node.kids.map(wire);
    if (node.key !== null) out.k = node.key;
    return out;
  };

  /** Key of each child: its own, or kind and position among the ones of that kind with no key. As in `tree.py`. */
  const keyed = (kids) => {
    const seen = {};
    return new Map(
      kids.map((kid) => {
        if (kid.key !== null) return [`k${JSON.stringify(kid.key)}`, kid];
        seen[kid.kind] = (seen[kid.kind] ?? -1) + 1;
        return [`i${kid.kind}:${seen[kid.kind]}`, kid];
      }),
    );
  };

  const diffProps = (old, now, out) => {
    for (const [name, value] of Object.entries(now.props))
      if (!same(old.props[name], value)) out.push(["set", now.id, name, copy(value)]);
    for (const name of Object.keys(old.props)) if (!(name in now.props)) out.push(["set", now.id, name, null]);
    const events = TAKE.nodes[now.n][NODE.ON];
    if (!same(TAKE.nodes[old.n][NODE.ON], events)) out.push(["set", now.id, "$on", events]);
  };

  const diffKids = (old, now, out) => {
    const before = keyed(old.kids);
    const after = keyed(now.kids);
    for (const [key, kid] of before) if (!after.has(key)) out.push(["remove", kid.id]);
    let last = -1;
    let moved = false;
    let at = 0;
    for (const [key, kid] of after) {
      const match = before.get(key);
      if (match) {
        diff(match, kid, out);
        const was = old.kids.indexOf(match);
        moved ||= was < last;
        last = was;
      } else out.push(["insert", now.id, at, wire(number(kid))]);
      at += 1;
    }
    if (moved) out.push(["order", now.id, now.kids.map((kid) => kid.id)]);
  };

  const diff = (old, now, out) => {
    if (old.kind !== now.kind || old.key !== now.key) return out.push(["replace", old.id, wire(number(now))]);
    now.id = old.id;
    if (old.n !== now.n) {
      diffProps(old, now, out);
      diffKids(old, now, out);
    } else old.kids.forEach((kid, i) => diff(kid, now.kids[i], out));
  };

  // ---------------------------------------------------------------- what the page asks

  /** One short line under the demo: this click needs the real thing. */
  const missing = () => {
    note.hidden = false;
  };

  const go = (target, extra) => {
    const next = grow(TAKE.places[target][0]);
    const patches = [];
    diff(tree, next, patches);
    place = target;
    tree = next;
    const nodes = walk(tree);
    for (const [op, ...args] of copy(extra)) patches.push(op === "echo" ? [op, nodes[args[0]].id, ...args.slice(1)] : [op, ...args]);
    if (patches.length) UI.receive({ op: "patch", patches });
  };

  const answer = (id, name, data) => {
    if (id === "app" || id === 0) return;
    const nodes = walk(tree);
    const popup = typeof id === "string";
    const at = nodes.findIndex((node) => node.id === id);
    if (!popup && !TAKE.nodes[nodes[at]?.n]?.[NODE.ON].includes(name)) return; // the control is gone, as in Python
    const ref = `${popup ? id : at}|${name}`;
    if (TAKE.local) {
      const prop = TAKE.local[ref];
      if (prop) UI.receive({ op: "patch", patches: [["set", id, prop, data]] });
      return;
    }
    const known = TAKE.maps[TAKE.answers[TAKE.places[place][1]][ref]];
    const found = known?.[ANY] ?? known?.[JSON.stringify(data)];
    if (found === undefined) return missing();
    note.hidden = true;
    Array.isArray(found) ? go(...found) : go(found, []);
  };

  UI.transport = {
    // later, as with a real process behind: the control finishes its own work first
    event: (id, name, data) => Promise.resolve().then(() => answer(id, name, data ?? null)),
    rows: async (id, start, end) => {
      const node = walk(tree).find((one) => one.id === id);
      const rows = TAKE.nodes[node?.n]?.[NODE.ROWS] ?? [];
      return { rows: copy(rows.slice(Math.max(0, start), end)), count: rows.length };
    },
    upload: async () => {
      missing();
      return { ok: false };
    },
    start() {
      tree = number(grow(TAKE.places[0][0]));
      UI.receive({ op: "mount", tree: wire(tree), ...window.ARDOR_CONFIG });
    },
  };

  // ---------------------------------------------------------------- the frame

  const tellSize = (first) => {
    const height = Math.ceil(document.body.getBoundingClientRect().height);
    if (height || first) window.parent.postMessage({ ardor: "size", height, first }, "*"); // 0 in a tab that is closed
  };

  window.addEventListener("message", (ev) => {
    if (ev.source === window.parent && ev.data?.ardor === "theme") UI.setTheme(ev.data.mode);
  });

  const boot = () => {
    TAKE = window.ARDOR_TAKE;
    note.querySelector("code").textContent = TAKE.command;
    if (TAKE.room) document.documentElement.style.setProperty("--room", TAKE.room);
    UI.transport.start();
    new ResizeObserver(() => tellSize(false)).observe(document.body);
    tellSize(true);
  };

  const name = location.search.slice(1);
  if (!/^[\w.]+$/.test(name)) return;
  const script = document.createElement("script");
  script.src = `demos/${name}.js`;
  script.onload = boot;
  document.head.append(script);
})();
