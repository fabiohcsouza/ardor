// A manual popover keeps the window above the page without blocking it or discarding its children.
const floatingNarrow = matchMedia("(max-width: 47.99rem)");
const FLOAT_GAP = 12;
const FLOAT_CORNER = 24;
const FLOAT_STEP = 8;
const FLOAT_STEP_BIG = 32;

function floatingFab(el) {
  const key = el._node.p.anchor;
  const target = key == null ? el._opener : byKey(key);
  return target?.matches(".ui-fab") ? target : null;
}

function floatingUnlink(el) {
  const fab = el._fab;
  if (fab?.getAttribute("aria-controls") === el.id) {
    for (const attr of ["aria-controls", "aria-expanded", "aria-haspopup"]) fab.removeAttribute(attr);
  }
  el._fab = null;
}

function floatingLink(el, open) {
  const fab = floatingFab(el);
  if (fab !== el._fab) floatingUnlink(el);
  if (!fab) return null;
  el._fab = fab;
  fab.setAttribute("aria-controls", el.id);
  fab.setAttribute("aria-haspopup", "dialog");
  fab.setAttribute("aria-expanded", String(open));
  return fab;
}

function floatingOrigin(el) {
  const fab = floatingFab(el);
  if (fab?.getClientRects().length) return panelPoint(el, fab, { side: "left", align: "end", gap: FLOAT_GAP });
  return panelPoint(el, null, {
    point: {
      x: window.innerWidth - el.offsetWidth - FLOAT_CORNER,
      y: window.innerHeight - el.offsetHeight - FLOAT_CORNER,
    },
  });
}

function floatingPlace(el) {
  floatingLink(el, true);
  const narrow = floatingNarrow.matches;
  el._handle.tabIndex = narrow ? -1 : 0;
  if (narrow) {
    el._handle.removeAttribute("aria-keyshortcuts");
    el._handle.removeAttribute("aria-description");
    el.style.left = el.style.top = "";
    return;
  }
  el._handle.setAttribute("aria-keyshortcuts", "ArrowLeft ArrowRight ArrowUp ArrowDown");
  el._handle.setAttribute("aria-description", UI.t("overlay.move_panel"));
  const base = floatingOrigin(el);
  positionPanel(el, null, { point: { x: base.x + el._dx, y: base.y + el._dy } });
}

function floatingMove(el, point) {
  if (floatingNarrow.matches) return;
  const base = floatingOrigin(el);
  const at = positionPanel(el, null, { point });
  el._dx = at.x - base.x;
  el._dy = at.y - base.y;
}

function floatingKeys(el, ev) {
  if (floatingNarrow.matches || ev.altKey || ev.ctrlKey || ev.metaKey) return;
  const step = ev.shiftKey ? FLOAT_STEP_BIG : FLOAT_STEP;
  const direction = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[ev.key];
  if (!direction) return;
  ev.preventDefault();
  const { left, top } = el.getBoundingClientRect();
  floatingMove(el, { x: left + direction[0], y: top + direction[1] });
}

function floatingDrag(el, handle) {
  let start;
  handle.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0 || start || floatingNarrow.matches) return;
    ev.preventDefault();
    handle.focus({ preventScroll: true });
    handle.setPointerCapture(ev.pointerId);
    const { left, top } = el.getBoundingClientRect();
    start = { id: ev.pointerId, x: ev.clientX - left, y: ev.clientY - top };
  });
  handle.addEventListener("pointermove", (ev) => {
    if (start?.id === ev.pointerId) floatingMove(el, { x: ev.clientX - start.x, y: ev.clientY - start.y });
  });
  handle.addEventListener("lostpointercapture", () => {
    start = null;
  });
}

function floatingOpen(el, open) {
  if (open === el.matches(":popover-open")) return;
  if (open) {
    const active = document.activeElement;
    el._opener = active === document.body ? floatingFab(el) : active;
    el.showPopover();
    el._stop = watchPanel(
      el,
      () => floatingFab(el),
      () => floatingPlace(el),
    );
    const first = el.querySelector("[autofocus]") || (floatingNarrow.matches ? el._close : el._handle);
    first.focus({ preventScroll: true });
    return;
  }
  const restore = el.contains(document.activeElement);
  el._stop?.();
  el.hidePopover();
  const fab = floatingLink(el, false);
  if (restore) (el._opener?.isConnected ? el._opener : fab)?.focus({ preventScroll: true });
}

function floatingClose(el) {
  if (!(el._node.on || []).includes("close")) floatingOpen(el, false);
  UI.emit(el._node.id, "close", false);
}

UI.kind("floating-panel", {
  create(node) {
    const el = UI.h("div", "ui-floating-panel");
    el.id = `ui-floating-panel-${node.id}`;
    el.setAttribute("popover", "manual");
    el.setAttribute("role", "dialog");
    const title = UI.h("h2", "ui-floating-title", node.p.title || UI.t("overlay.panel"));
    title.id = `${el.id}-title`;
    el.setAttribute("aria-labelledby", title.id);
    const handle = UI.h("div", "ui-floating-handle");
    handle.setAttribute("role", "group");
    handle.setAttribute("aria-labelledby", title.id);
    handle.append(UI.glyph("span", "ui-floating-grip", "grip-horizontal", 16), title);
    handle.addEventListener("keydown", (ev) => floatingKeys(el, ev));
    floatingDrag(el, handle);
    const close = UI.glyph("button", "ui-modal-close", "x");
    close.type = "button";
    close.setAttribute("aria-label", UI.t("common.close"));
    close.addEventListener("click", () => floatingClose(el));
    const head = UI.h("div", "ui-floating-header");
    const body = UI.h("div", "ui-floating-body");
    head.append(handle, close);
    el.append(head, body);
    Object.assign(el, { _slot: body, _title: title, _handle: handle, _close: close, _dx: 0, _dy: 0 });
    el.addEventListener("keydown", (ev) => {
      if (ev.key !== "Escape" || ev.defaultPrevented || ev.isComposing) return;
      if (el.contains(ev.target.closest("dialog"))) return; // a Dialog inside the panel closes itself
      ev.preventDefault();
      floatingClose(el);
    });
    return el;
  },
  mounted(el) {
    queueMicrotask(() => {
      if (!el.isConnected) return;
      floatingLink(el, false);
      floatingOpen(el, el._node.p.open);
    });
  },
  update(el, prop, value) {
    if (prop === "open") floatingOpen(el, !!value);
    else if (prop === "title") el._title.textContent = value || UI.t("overlay.panel");
    else if (prop === "anchor") floatingLink(el, el.matches(":popover-open"));
    else return false;
    return true;
  },
  removed(el) {
    el._stop?.();
    floatingUnlink(el);
  },
});
