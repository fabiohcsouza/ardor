// Find inside a document component (`UI.find.attach`). BlockEditor, Markdown and Chat share one bar and one search:
// matches live in the CSS Custom Highlight API, so the content DOM is never changed; editors replace through their
// own input path. Ctrl/Cmd+F opens it for the component that has focus, a click or a selection inside; a lone block
// editor or chat (options.fallback) also claims it with nothing focused, while Markdown leaves it to the browser.

const FIND_ALL = "ardor-find"; // ::highlight(ardor-find) in 06-find.css
const FIND_CURRENT = "ardor-find-current";
const FIND_SKIP =
  "script,style,button,input,textarea,select,.ui-find-wrap,.ui-code-lang,.ui-block-view,[hidden],[aria-hidden='true']";
const FIND_BLOCKS = "h1,h2,h3,h4,h5,h6,p,li,blockquote,pre,td,th";
const FIND_OUTSIDE = "input,textarea,select,button,a[href],[contenteditable],[tabindex],dialog[open],.ui-find-wrap";
const findHosts = new Set();
const findPointer = { target: null };
let findKeysWired = false;
let findOwner = null;

function findVisible(root) {
  return root.isConnected && root.getClientRects().length > 0 && getComputedStyle(root).visibility !== "hidden";
}

function findTextNodes(container) {
  const nodes = [];
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      if (!node.nodeValue || !node.parentElement) return NodeFilter.FILTER_REJECT;
      if (node.parentElement.closest(FIND_SKIP)) return NodeFilter.FILTER_REJECT;
      return NodeFilter.FILTER_ACCEPT;
    },
  });
  for (let node = walker.nextNode(); node; node = walker.nextNode()) nodes.push(node);
  return nodes;
}

function findGroup(container, nodes) {
  let text = "";
  const parts = [];
  for (const node of nodes) {
    parts.push({ node, at: text.length });
    text += node.nodeValue;
  }
  return { container, text, parts };
}

/** A range over `[start, start + length)` of a group's text, following the text nodes it spans. */
function findRange(group, start, length) {
  const range = document.createRange();
  let began = false;
  for (const part of group.parts) {
    const len = part.node.nodeValue.length;
    const end = part.at + len;
    if (!began && start < end) {
      range.setStart(part.node, Math.max(0, start - part.at));
      began = true;
    }
    if (began && start + length <= end) {
      range.setEnd(part.node, start + length - part.at);
      return range;
    }
  }
  return null;
}

/** Markdown-like content: text nodes are grouped by their nearest block, so a match never crosses paragraphs. */
function findBlockGroups(scope) {
  const groups = new Map();
  const walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      if (!node.nodeValue || !node.parentElement) return NodeFilter.FILTER_REJECT;
      if (node.parentElement.closest(FIND_SKIP)) return NodeFilter.FILTER_REJECT;
      return NodeFilter.FILTER_ACCEPT;
    },
  });
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!node.nodeValue.trim()) continue;
    const block = node.parentElement.closest(FIND_BLOCKS);
    const holder = block && scope.contains(block) ? block : scope;
    if (!groups.has(holder)) groups.set(holder, []);
    groups.get(holder).push(node);
  }
  return [...groups].map(([container, nodes]) => findGroup(container, nodes));
}

function findGroups(host) {
  const { options, root } = host;
  if (options.groups) {
    return options
      .groups()
      .map((container) => findGroup(container, findTextNodes(container)))
      .filter((group) => group.text);
  }
  const scopes = options.scopes ? options.scopes() : [root];
  return scopes.flatMap(findBlockGroups);
}

/** Every match of `needle` in the host's groups, in reading order. */
// shortcut: case is folded with `toLowerCase()`; a few letters whose lowercase changes length can shift a mark
function findMatches(host, needle) {
  const lower = needle.toLowerCase();
  const length = needle.length;
  const matches = [];
  for (const group of findGroups(host)) {
    const haystack = group.text.toLowerCase();
    let at = 0;
    while (at <= haystack.length - lower.length) {
      const hit = haystack.indexOf(lower, at);
      if (hit < 0) break;
      const range = findRange(group, hit, length);
      if (range) matches.push({ range });
      at = hit + Math.max(1, lower.length);
    }
  }
  return matches;
}

function findHighlights(host) {
  const st = host._find;
  if (!(window.Highlight && CSS.highlights)) return;
  if (st.matches.length) {
    const all = new Highlight();
    for (const match of st.matches) all.add(match.range);
    CSS.highlights.set(FIND_ALL, all);
    CSS.highlights.set(FIND_CURRENT, new Highlight(st.matches[st.index].range));
  } else {
    CSS.highlights.delete(FIND_ALL);
    CSS.highlights.delete(FIND_CURRENT);
  }
}

function findPaint(host) {
  const st = host._find;
  const total = st.matches.length;
  if (!st.input.value) st.count.textContent = "";
  else if (!total) st.count.textContent = UI.t("common.no_results");
  else st.count.textContent = UI.t("common.n_of", { n: st.index + 1, total });
  st.prev.disabled = !total;
  st.next.disabled = !total;
  if (st.replaceBtn) st.replaceBtn.disabled = st.replaceAllBtn.disabled = !total;
  findHighlights(host);
}

function findReveal(match) {
  const node = match.range.startContainer;
  const el = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
  el?.scrollIntoView({ block: "nearest", inline: "nearest" });
}

function findSync(host, keepIndex = true) {
  const st = host._find;
  if (!st.open) return;
  const had = keepIndex ? st.index : -1;
  st.matches = st.input.value ? findMatches(host, st.input.value) : [];
  if (!st.matches.length) st.index = -1;
  else st.index = had >= 0 ? Math.min(had, st.matches.length - 1) : 0;
  findPaint(host);
}

function findStep(host, way) {
  const st = host._find;
  if (!st.open || !st.matches.length) return;
  st.index = (st.index + way + st.matches.length) % st.matches.length;
  findPaint(host);
  findReveal(st.matches[st.index]);
}

function findCanReplace(host) {
  const { options } = host;
  return !!options.replace && (!options.editable || options.editable());
}

function findReplace(host) {
  const st = host._find;
  if (!st.open || !st.matches.length || !findCanReplace(host)) return;
  const focusBack = st.bar.contains(document.activeElement) ? document.activeElement : null;
  const match = st.matches[st.index];
  if (!host.options.replace(match.range, st.repl.value)) return;
  findSync(host);
  if (st.index >= 0) findReveal(st.matches[st.index]);
  focusBack?.focus({ preventScroll: true });
}

/** The last match of `needle` in `group` ending no later than `limit`. */
function findLastBefore(group, needle, limit) {
  const lower = needle.toLowerCase();
  const haystack = group.text.toLowerCase();
  let at = 0;
  let last = null;
  while (at <= haystack.length - lower.length) {
    const hit = haystack.indexOf(lower, at);
    if (hit < 0) break;
    if (hit + needle.length <= limit) {
      const range = findRange(group, hit, needle.length);
      if (range) last = { start: hit, range };
    }
    at = hit + Math.max(1, lower.length);
  }
  return last;
}

function findReplaceAll(host) {
  const st = host._find;
  if (!st.open || !st.matches.length || !findCanReplace(host)) return;
  const focusBack = st.bar.contains(document.activeElement) ? document.activeElement : null;
  const needle = st.input.value;
  const text = st.repl.value;
  const containers = findGroups(host).map((group) => group.container);
  for (let i = containers.length - 1; i >= 0; i--) {
    const container = containers[i];
    let limit = Infinity;
    // Right to left, so a replacement never moves the matches still to replace.
    while (container.isConnected) {
      const group = findGroup(container, findTextNodes(container));
      const match = findLastBefore(group, needle, limit);
      if (!match) break;
      limit = match.start;
      if (!host.options.replace(match.range, text)) break;
    }
  }
  st.index = -1;
  findSync(host, false);
  focusBack?.focus({ preventScroll: true });
}

function findInput(key, cls) {
  const box = UI.h("div", `ui-input sm ${cls}`);
  const input = UI.h("input", "ui-input-control");
  const label = UI.t(key);
  input.type = "text";
  input.placeholder = label;
  input.setAttribute("aria-label", label);
  input.autocomplete = "off";
  input.spellcheck = false;
  box.append(input);
  return { box, input };
}

function findButton(key, icon, cls, run) {
  const label = UI.t(key);
  const button = UI.h("button", `ui-button ghost sm icon-only ${cls}`);
  button.type = "button";
  button.title = label;
  button.setAttribute("aria-label", label);
  button.append(UI.icon(icon, 16));
  button.addEventListener("click", run);
  return button;
}

function findClose(host, restore = true) {
  const st = host._find;
  if (!st?.open) return;
  st.open = false;
  clearTimeout(st.timer);
  st.observer?.disconnect();
  st.observer = null;
  if (findOwner === host) {
    CSS.highlights?.delete(FIND_ALL);
    CSS.highlights?.delete(FIND_CURRENT);
    findOwner = null;
  }
  const prev = st.prevFocus;
  st.wrap?.remove();
  st.wrap = st.bar = st.input = st.count = st.prev = st.next = st.repl = st.replaceBtn = st.replaceAllBtn = null;
  st.matches = [];
  st.index = -1;
  if (restore && prev?.isConnected && host.root.contains(prev)) prev.focus({ preventScroll: true });
}

function findOpen(host) {
  const st = host._find;
  if (st.open) {
    st.input.focus();
    st.input.select();
    return;
  }
  for (const other of findHosts) if (other !== host && other._find.open) findClose(other, false);
  st.open = true;
  findOwner = host;
  st.prevFocus = document.activeElement;

  const bar = UI.h("div", "ui-find");
  bar.setAttribute("role", "search");
  bar.setAttribute("aria-label", UI.t("find.label"));
  const row = UI.h("div", "ui-find-row");
  const search = findInput("find.placeholder", "ui-find-search");
  const count = UI.h("span", "ui-find-count");
  count.setAttribute("aria-live", "polite");
  const prev = findButton("find.previous", "up", "ui-find-prev", () => findStep(host, -1));
  const next = findButton("find.next", "down", "ui-find-next", () => findStep(host, 1));
  const close = findButton("find.close", "x", "ui-find-close", () => findClose(host));
  row.append(search.box, count, prev, next, close);
  bar.append(row);

  st.wrap = UI.h("div", "ui-find-wrap");
  st.bar = bar;
  st.input = search.input;
  st.count = count;
  st.prev = prev;
  st.next = next;
  st.repl = null;
  st.replaceBtn = null;
  st.replaceAllBtn = null;
  st.matches = [];
  st.index = -1;
  st.timer = 0;
  st.observer = null;

  if (findCanReplace(host)) {
    const replRow = UI.h("div", "ui-find-row ui-find-replace");
    const repl = findInput("find.replace_placeholder", "ui-find-replace-input");
    const replaceBtn = UI.h("button", "ui-button outline sm ui-find-replace-btn", UI.t("find.replace"));
    const replaceAllBtn = UI.h("button", "ui-button outline sm ui-find-replace-all", UI.t("find.replace_all"));
    replaceBtn.type = replaceAllBtn.type = "button";
    replaceBtn.addEventListener("click", () => findReplace(host));
    replaceAllBtn.addEventListener("click", () => findReplaceAll(host));
    replRow.append(repl.box, replaceBtn, replaceAllBtn);
    bar.append(replRow);
    st.repl = repl.input;
    st.replaceBtn = replaceBtn;
    st.replaceAllBtn = replaceAllBtn;
    repl.input.addEventListener("input", () => {
      findPaint(host);
    });
    repl.input.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        ev.stopPropagation();
        findReplace(host);
      }
    });
  }

  bar.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") {
      ev.preventDefault();
      ev.stopPropagation();
      findClose(host);
    } else if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && ev.key.toLowerCase() === "f" && !UI.appKey(ev)) {
      ev.preventDefault();
      ev.stopPropagation();
      st.input.focus();
      st.input.select();
    }
  });
  search.input.addEventListener("input", () => {
    findSync(host, false);
    if (st.index >= 0) findReveal(st.matches[st.index]);
  });
  search.input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      ev.preventDefault();
      ev.stopPropagation();
      findStep(host, ev.shiftKey ? -1 : 1);
    }
  });

  st.wrap.append(bar);
  host.root.insertBefore(st.wrap, host.root.firstChild);
  findPaint(host);
  st.input.focus();
  st.input.select();

  st.observer = new MutationObserver((changes) => {
    if (st.wrap.contains(st.bar) && changes.every((change) => st.wrap.contains(change.target))) return;
    if (!st.wrap.isConnected) host.root.insertBefore(st.wrap, host.root.firstChild);
    clearTimeout(st.timer);
    st.timer = setTimeout(() => {
      if (st.open) findSync(host);
    }, 0);
  });
  st.observer.observe(host.root, { childList: true, subtree: true, characterData: true });
}

function findTarget() {
  const hosts = [...findHosts].filter((host) => findVisible(host.root));
  if (!hosts.length) return null;
  const active = document.activeElement;
  if (active) {
    let inside = null;
    for (const host of hosts)
      if (host.root.contains(active) && (!inside || inside.root.contains(host.root))) inside = host;
    if (inside) return inside;
  }
  if (active && active !== document.body && active !== document.documentElement && active.closest(FIND_OUTSIDE))
    return null;
  if (findPointer.target && hosts.includes(findPointer.target)) return findPointer.target;
  const selection = getSelection();
  const anchor = selection?.rangeCount ? selection.anchorNode : null;
  if (anchor) {
    const node = anchor.nodeType === Node.ELEMENT_NODE ? anchor : anchor.parentElement;
    const host = hosts.find((one) => node && one.root.contains(node));
    if (host) return host;
  }
  return hosts.length === 1 && hosts[0].options.fallback ? hosts[0] : null;
}

function findKeydown(ev) {
  if (ev.defaultPrevented || ev.repeat || ev.altKey || ev.shiftKey) return;
  if (!(ev.ctrlKey || ev.metaKey) || ev.key.toLowerCase() !== "f" || UI.appKey(ev)) return;
  const host = findTarget();
  if (!host) return;
  ev.preventDefault();
  ev.stopPropagation();
  findOpen(host);
}

function findWireKeys() {
  if (findKeysWired) return;
  findKeysWired = true;
  document.addEventListener(
    "pointerdown",
    (ev) => {
      let best = null;
      for (const host of findHosts) {
        if (host.root.contains(ev.target) && (!best || best.root.contains(host.root))) best = host;
      }
      findPointer.target = best;
    },
    true,
  );
  document.addEventListener("keydown", findKeydown);
}

function findAttach(root, options = {}) {
  if (root._findHost) return;
  const host = { root, options, _find: { open: false, matches: [], index: -1 } };
  root._findHost = host;
  findHosts.add(host);
  findWireKeys();
}

function findDetach(root) {
  const host = root._findHost;
  if (!host) return;
  findClose(host);
  findHosts.delete(host);
  if (findPointer.target === host) findPointer.target = null;
  delete root._findHost;
}

UI.find = { attach: findAttach, detach: findDetach };
