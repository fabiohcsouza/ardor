// Boards: Kanban (draggable cards) and Tour (step by step over the page).

const KANBAN_SETTLE = 600; // ms until the board is rebuilt from Python's data, if it did not answer the move

const kanbanCopy = (cols) => cols.map((col) => ({ ...col, cards: col.cards.map((card) => ({ ...card })) }));
const kanbanLaneCopy = (lanes) => (lanes || []).map((lane) => ({ ...lane }));

function kanbanCellCards(el, ci, li) {
  const lane = el._lanes[li];
  if (!lane) return el._cols[ci].cards;
  return el._cols[ci].cards.filter((card) => (card.lane ?? "") === lane.id);
}

const kanbanCellCount = (el, ci, li) => kanbanCellCards(el, ci, li).length;
const kanbanCardAt = (el, ci, li, ki) => kanbanCellCards(el, ci, li)[ki];

function kanbanFind(el, id) {
  for (const [ci, col] of el._cols.entries()) {
    const card = col.cards.find((c) => c.id === id);
    if (!card) continue;
    const li = el._lanes.length
      ? Math.max(
          0,
          el._lanes.findIndex((lane) => lane.id === (card.lane ?? "")),
        )
      : 0;
    const ki = kanbanCellCards(el, ci, li).findIndex((c) => c.id === id);
    return [ci, li, ki];
  }
  return [-1, 0, -1];
}

function kanbanMoveCard(el, card, fromCi, toCi, toLi, toKi) {
  const source = el._cols[fromCi];
  const at = source.cards.indexOf(card);
  if (at >= 0) source.cards.splice(at, 1);
  const col = el._cols[toCi];
  const lane = el._lanes[toLi];
  if (lane) card.lane = lane.id;
  const others = kanbanCellCards(el, toCi, toLi).filter((c) => c !== card);
  if (toKi < others.length) col.cards.splice(col.cards.indexOf(others[toKi]), 0, card);
  else if (others.length) col.cards.splice(col.cards.indexOf(others[others.length - 1]) + 1, 0, card);
  else col.cards.push(card);
}

function kanbanCardEl(el, card) {
  const p = el._node.p;
  const box = UI.h("div", "ui-kanban-card");
  box.dataset.card = card.id;
  box.setAttribute("role", "listitem");
  box.tabIndex = 0;
  const head = UI.h("div", "ui-kanban-card-head");
  head.append(UI.h("span", "ui-kanban-card-title", card.title));
  if (p.movable) {
    const grip = UI.icon(p.grip_icon, 14);
    grip.classList.add("ui-kanban-grip");
    grip.setAttribute("aria-hidden", "true");
    head.append(grip);
  }
  box.append(head);
  if (card.description) box.append(UI.h("p", "ui-kanban-card-text", card.description));
  if (card.badge) box.append(UI.h("span", `ui-badge ${card.tone || "secondary"}`, card.badge));
  if (p.movable) {
    box.setAttribute("aria-roledescription", UI.t("board.draggable"));
    UI.drag.press(box, (ev) => kanbanPointer(el, box, ev));
  }
  if (p.openable) {
    box.classList.add("openable");
    // a drag also ends in a click: only a press that did not move opens
    box.addEventListener("click", () => !el._dragged && UI.emit(el._node.id, "open", card.id));
  }
  box.addEventListener("keydown", (ev) => kanbanKey(el, box, ev));
  return box;
}

function kanbanAddEl(el, col, lane) {
  const add = UI.h("button", "ui-kanban-add");
  add.type = "button";
  add.append(UI.icon(el._node.p.add_icon, 14), UI.h("span", "", UI.t("common.new")));
  add.addEventListener("click", () => UI.emit(el._node.id, "add", el._lanes.length ? [col.id, lane.id] : col.id));
  return add;
}

function kanbanCellEl(el, col, lane, label, cards) {
  const sec = UI.h("section", "ui-kanban-col");
  sec.dataset.col = col.id;
  if (lane) sec.dataset.lane = lane.id;
  sec.setAttribute("aria-label", label);
  const list = UI.h("div", "ui-kanban-list");
  list.setAttribute("role", "list");
  list.setAttribute("aria-label", label);
  list.append(...cards.map((card) => kanbanCardEl(el, card)));
  if (!cards.length) list.append(UI.h("div", "ui-kanban-empty", UI.t("board.empty")));
  sec.append(list);
  if (el._node.p.addable) sec.append(kanbanAddEl(el, col, lane));
  return sec;
}

function kanbanRender(el) {
  const grabbed = el._grab?.id;
  const focused = grabbed ?? document.activeElement?.closest?.(".ui-kanban-card")?.dataset.card;
  el._rendering = true;
  el.classList.remove("reordering");
  if (!el._lanes.length) {
    el._board.classList.remove("lanes");
    el._board.style.gridTemplateColumns = "";
    el._board.replaceChildren(
      ...el._cols.map((col) => {
        const label = col.title;
        const sec = kanbanCellEl(el, col, null, label, col.cards);
        const head = UI.h("div", "ui-kanban-head");
        head.append(
          UI.h("h3", "ui-kanban-title", col.title),
          UI.h("span", "ui-badge secondary", String(col.cards.length)),
        );
        sec.prepend(head);
        return sec;
      }),
    );
  } else {
    el._board.classList.add("lanes");
    el._board.style.gridTemplateColumns = `minmax(6rem, max-content) repeat(${el._cols.length}, minmax(11rem, 1fr))`;
    const parts = [UI.h("div", "ui-kanban-corner")];
    for (const col of el._cols) {
      const head = UI.h("div", "ui-kanban-colhead");
      head.append(
        UI.h("h3", "ui-kanban-title", col.title),
        UI.h("span", "ui-badge secondary", String(col.cards.length)),
      );
      parts.push(head);
    }
    el._lanes.forEach((lane, li) => {
      const title = UI.h("h3", "ui-kanban-lane-title", lane.title);
      parts.push(title);
      for (const col of el._cols) {
        parts.push(
          kanbanCellEl(el, col, lane, `${col.title} - ${lane.title}`, kanbanCellCards(el, el._cols.indexOf(col), li)),
        );
      }
    });
    el._board.replaceChildren(...parts);
  }
  for (const card of el._board.querySelectorAll(".ui-kanban-card")) {
    card.classList.toggle("grabbed", card.dataset.card === grabbed);
  }
  // dropped with the mouse: the card is already under the pointer, focusing must not scroll the page
  if (focused) el._board.querySelector(`[data-card="${CSS.escape(focused)}"]`)?.focus({ preventScroll: !grabbed });
  el._rendering = false;
}

// If Python did not answer the move (a handler that ignores it), go back to what it sent last.
function kanbanSettle(el) {
  clearTimeout(el._settle);
  el._settle = setTimeout(() => {
    el._cols = kanbanCopy(el._node.p.columns);
    kanbanRender(el);
  }, KANBAN_SETTLE);
}

function kanbanEmit(el, id, ci, li, ki) {
  const data = el._lanes.length ? [id, el._cols[ci].id, el._lanes[li].id, ki] : [id, el._cols[ci].id, ki];
  UI.emit(el._node.id, "move", data);
  kanbanSettle(el);
}

// ---- keyboard: Space picks up and drops, arrows move, Esc cancels

function kanbanHolds(el, card, [ci, li, ki]) {
  const col = el._cols[ci];
  const total = kanbanCellCount(el, ci, li);
  if (!el._lanes.length) {
    return UI.t("board.holds", { title: card.title, at: ki + 1, total, column: col.title });
  }
  return UI.t("board.holds_lane", {
    title: card.title,
    at: ki + 1,
    total,
    column: col.title,
    lane: el._lanes[li].title,
  });
}

function kanbanGrabMove(el, key) {
  const g = el._grab;
  const [ci, li, ki] = kanbanFind(el, g.id);
  const horizontal = key === "ArrowLeft" || key === "ArrowRight";
  const vertical = key === "ArrowUp" || key === "ArrowDown";
  if (!horizontal && !vertical) return;
  let nc = ci;
  let nli = li;
  let nk = ki;
  if (horizontal) {
    nc = ci + (key === "ArrowLeft" ? -1 : 1);
    if (nc < 0 || nc >= el._cols.length) return;
    const room = kanbanCellCount(el, nc, li) - (nc === ci ? 1 : 0);
    nk = Math.max(0, Math.min(ki, room));
  } else {
    const dir = key === "ArrowUp" ? -1 : 1;
    const room = kanbanCellCount(el, ci, li) - 1;
    const next = ki + dir;
    if (next >= 0 && next <= room) {
      nk = next;
    } else if (el._lanes.length > 1) {
      nli = li + dir;
      if (nli < 0 || nli >= el._lanes.length) return;
      nk = Math.max(0, Math.min(ki, kanbanCellCount(el, ci, nli)));
    } else return;
  }
  if (nc === ci && nli === li && nk === ki) return;
  const card = kanbanCardAt(el, ci, li, ki);
  kanbanMoveCard(el, card, ci, nc, nli, nk);
  kanbanRender(el);
  UI.drag.say(el, kanbanHolds(el, card, [nc, nli, nk]));
}

function kanbanDrop(el, cancel) {
  const g = el._grab;
  el._grab = null;
  const [ci, li, ki] = kanbanFind(el, g.id);
  const card = kanbanCardAt(el, ci, li, ki);
  const same = ci === g.from[0] && li === g.from[1] && ki === g.from[2];
  if (cancel || same) {
    el._cols = kanbanCopy(el._node.p.columns);
    kanbanRender(el);
    UI.drag.say(el, UI.t(cancel ? "board.move_cancelled" : "board.not_moved", { title: card.title }));
    return;
  }
  kanbanRender(el);
  UI.drag.say(el, UI.t("board.dropped", { holds: kanbanHolds(el, card, [ci, li, ki]) }));
  kanbanEmit(el, g.id, ci, li, ki);
}

function kanbanFocusNear(el, card, key) {
  const [ci, li, ki] = kanbanFind(el, card.dataset.card);
  let next;
  if (key === "ArrowUp" || key === "ArrowDown") {
    const dir = key === "ArrowUp" ? -1 : 1;
    next = kanbanCellCards(el, ci, li)[ki + dir];
    if (!next && el._lanes.length > 1) {
      for (let at = li + dir; at >= 0 && at < el._lanes.length; at += dir) {
        const cards = kanbanCellCards(el, ci, at);
        if (cards.length) {
          next = dir < 0 ? cards[cards.length - 1] : cards[0];
          break;
        }
      }
    }
  } else {
    const nc = ci + (key === "ArrowLeft" ? -1 : 1);
    if (nc >= 0 && nc < el._cols.length) {
      const cards = kanbanCellCards(el, nc, li);
      next = cards[Math.min(ki, cards.length - 1)];
    }
  }
  if (next) el._board.querySelector(`[data-card="${CSS.escape(next.id)}"]`)?.focus();
}

function kanbanKey(el, card, ev) {
  if (ev.target !== card) return;
  const id = card.dataset.card;
  const arrow = ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(ev.key);
  const movable = el._node.p.movable;
  if (!el._grab) {
    if (ev.key === "Enter" && el._node.p.openable) {
      ev.preventDefault();
      UI.emit(el._node.id, "open", id);
    } else if (movable && (ev.key === " " || ev.key === "Enter")) {
      ev.preventDefault();
      const at = kanbanFind(el, id);
      el._grab = { id, from: at };
      card.classList.add("grabbed");
      UI.drag.say(el, UI.t("board.picked_up", { holds: kanbanHolds(el, kanbanCardAt(el, ...at), at) }));
    } else if (arrow) {
      ev.preventDefault();
      kanbanFocusNear(el, card, ev.key);
    }
    return;
  }
  if (arrow) kanbanGrabMove(el, ev.key);
  else if (ev.key === " " || ev.key === "Enter") kanbanDrop(el, false);
  else if (ev.key === "Escape") {
    ev.stopPropagation(); // does not close the surrounding dialog
    kanbanDrop(el, true);
  } else return;
  ev.preventDefault();
}

// ---- pointer: the card follows the mouse; the neighbors make room (without native drag, which freezes Qt)

function kanbanPointer(el, card, ev) {
  if (ev.button !== 0 || el._grab) return;
  const laneMode = el._lanes.length > 0;
  const cells = [...el._board.querySelectorAll(".ui-kanban-col")];
  if (!cells.length) return;
  const lists = cells.map((cell) => cell.querySelector(".ui-kanban-list"));
  const rects = cells.map((cell) => cell.getBoundingClientRect());
  const cellCoords = cells.map((cell, index) => {
    const ci = el._cols.findIndex((col) => col.id === cell.dataset.col);
    const li = laneMode
      ? Math.max(
          0,
          el._lanes.findIndex((lane) => lane.id === cell.dataset.lane),
        )
      : 0;
    return { cell, ci, li, index };
  });
  const cellMap = new Map(cellCoords.map((entry) => [`${entry.ci}:${entry.li}`, entry.index]));
  const items = lists.map((list) => [...list.querySelectorAll(".ui-kanban-card")]);
  const boxes = new Map(items.flat().map((c) => [c, c.getBoundingClientRect()]));
  const fromEntry = cellCoords.find((entry) => entry.cell === card.closest(".ui-kanban-col"));
  if (!fromEntry) return;
  const fromCell = fromEntry.index;
  const fromKi = items[fromCell].indexOf(card);
  const me = boxes.get(card);
  if (fromKi < 0 || !me) return;
  const step = me.height + (Number.parseFloat(getComputedStyle(lists[fromCell]).rowGap) || 0);
  const shifts = new Map();
  const origin = rects[0];
  const colRects = el._cols.map((_, ci) => rects[cellCoords.find((entry) => entry.ci === ci)?.index ?? 0]);
  const laneRects = laneMode
    ? el._lanes.map((_, li) => rects[cellCoords.find((entry) => entry.li === li)?.index ?? 0])
    : [origin];
  const columnAt = (x) => {
    for (let i = 0; i < colRects.length; i++) if (x < colRects[i].right) return i;
    return colRects.length - 1;
  };
  const laneAt = (y) => {
    if (!laneMode) return 0;
    for (let i = 0; i < laneRects.length; i++) if (y < laneRects[i].bottom) return i;
    return laneRects.length - 1;
  };
  let toCell = fromCell;
  let toKi = fromKi;
  el._dragged = false;
  const start = () => {
    el._dragged = true;
    el.classList.add("reordering");
    card.classList.add("dragging");
  };
  const move = (e) => {
    // the page scrolled mid-drag: boxes were measured at the start, so subtract how far the board moved
    const now = cells[0].getBoundingClientRect();
    const dx = e.clientX - ev.clientX - (now.left - origin.left);
    const dy = e.clientY - ev.clientY - (now.top - origin.top);
    card.style.transform = `translate(${dx}px, ${dy}px) rotate(1.5deg)`;
    const cx = me.left + me.width / 2 + dx;
    const cy = me.top + me.height / 2 + dy;
    const target = cellMap.get(`${columnAt(cx)}:${laneAt(cy)}`) ?? fromCell;
    const others = items[target].filter((c) => c !== card);
    toCell = target;
    toKi = others.filter((c) => cy > boxes.get(c).top + boxes.get(c).height / 2).length;
    cells.forEach((cell, k) => {
      cell.classList.toggle("over", k === target && k !== fromCell);
    });
    items.forEach((cards, k) => {
      cards.forEach((c, j) => {
        if (c === card) return;
        const kk = items[k].filter((x) => x !== card).indexOf(c);
        const shift = (k === fromCell && j > fromKi ? -step : 0) + (k === toCell && kk >= toKi ? step : 0);
        shifts.set(c, shift);
        c.style.transform = shift ? `translateY(${shift}px)` : "";
      });
    });
  };
  const end = (dropped) => {
    for (const cell of cells) cell.classList.remove("over");
    const changed = dropped && (toCell !== fromCell || toKi !== fromKi);
    if (!changed) {
      for (const c of items.flat()) c.style.transform = "";
      card.addEventListener("transitionend", () => el.classList.remove("reordering"), { once: true });
      card.classList.remove("dragging");
      return;
    }
    // snaps into the new place and waits for Python to send the board in the new order
    const others = items[toCell].filter((c) => c !== card);
    const list = lists[toCell].getBoundingClientRect();
    const now = cells[0].getBoundingClientRect(); // the boxes are the ones from the start: subtract what the page scrolled
    const left = list.left - (now.left - origin.left);
    const prev = others[toKi - 1];
    const top = prev
      ? boxes.get(prev).bottom + (shifts.get(prev) || 0) + step - me.height
      : list.top - (now.top - origin.top);
    card.classList.add("settling");
    card.style.transform = `translate(${left - me.left}px, ${top - me.top}px)`;
    const target = cellCoords[toCell];
    kanbanEmit(el, card.dataset.card, target.ci, target.li, toKi);
  };
  UI.drag.track(ev, { start, move, end });
}

UI.kind("kanban", {
  leaf: true,
  create(node) {
    const el = UI.h("div", "ui-kanban");
    const board = UI.h("div", "ui-kanban-board");
    board.setAttribute("role", "group");
    if (node.p.label) board.setAttribute("aria-label", node.p.label);
    const live = UI.drag.region("assertive");
    el.append(board, live);
    Object.assign(el, {
      _board: board,
      _live: live,
      _cols: kanbanCopy(node.p.columns),
      _lanes: kanbanLaneCopy(node.p.lanes),
      _grab: null,
    });
    el._node = node; // the first draw already needs the node (the core restores it later)
    kanbanRender(el);
    // focus leaves with a card picked up: drops it back in place
    el.addEventListener("focusout", (ev) => {
      if (el._grab && !el._rendering && ev.relatedTarget?.dataset?.card !== el._grab.id) kanbanDrop(el, true);
    });
    return el;
  },
  update(el, prop) {
    if (prop !== "columns" && prop !== "lanes") return false;
    clearTimeout(el._settle);
    el._grab = null;
    el._cols = kanbanCopy(el._node.p.columns);
    el._lanes = kanbanLaneCopy(el._node.p.lanes);
    kanbanRender(el);
    return true;
  },
});

// ---------------------------------------------------------------- Tour

const TOUR_PAD = 6; // px of slack of the cutout around the target
const TOUR_GAP = 14; // px between the target and the bubble

function tourTarget(name) {
  return document.getElementById(name) || document.querySelector(`[data-key="${CSS.escape(name)}"]`);
}

function tourButton(label, variant, onClick) {
  const btn = UI.h("button", `ui-button ${variant} sm`, label);
  btn.type = "button";
  btn.addEventListener("click", onClick);
  return btn;
}

function tourPlace(el) {
  if (!el.isConnected || !el.matches(":popover-open")) return;
  const { _card: card, _spot: spot, _target: target } = el;
  const rect = target?.isConnected ? target.getBoundingClientRect() : null;
  el.classList.toggle("no-target", !rect);
  if (!rect) {
    card.style.left = `${Math.max(8, (window.innerWidth - card.offsetWidth) / 2)}px`;
    card.style.top = `${Math.max(8, (window.innerHeight - card.offsetHeight) / 3)}px`;
    return;
  }
  Object.assign(spot.style, {
    left: `${rect.left - TOUR_PAD}px`,
    top: `${rect.top - TOUR_PAD}px`,
    width: `${rect.width + 2 * TOUR_PAD}px`,
    height: `${rect.height + 2 * TOUR_PAD}px`,
  });
  positionPanel(card, target, { side: el._step.side, align: "center", gap: TOUR_GAP });
}

function tourCard(el, step, at, total) {
  const id = el._node.id;
  const title = UI.h("h2", "ui-tour-title", step.title);
  title.id = `ui-tour-${id}-title`;
  const text = UI.h("p", "ui-tour-text", step.text);
  text.id = `ui-tour-${id}-text`;
  text.hidden = !step.text;
  const last = at === total - 1;
  const skip = tourButton(UI.t("tour.skip"), "ghost", () => UI.emit(id, "close"));
  skip.hidden = last;
  const back = tourButton(UI.t("tour.back"), "outline", () => UI.emit(id, "step", at - 1));
  back.hidden = at === 0;
  const next = tourButton(last ? UI.t("tour.finish") : UI.t("common.next"), "default", () =>
    last ? UI.emit(id, "close") : UI.emit(id, "step", at + 1),
  );
  next.dataset.primary = "";
  const foot = UI.h("div", "ui-tour-foot");
  foot.append(UI.h("span", "ui-tour-count", UI.t("common.n_of", { n: at + 1, total })), UI.h("div", "ui-tour-actions"));
  foot.lastChild.append(skip, back, next);
  el._card.replaceChildren(title, text, foot);
  el._card.setAttribute("aria-labelledby", title.id);
  el._card.setAttribute("aria-describedby", text.id);
  return next;
}

function tourKey(el, ev) {
  const id = el._node.id;
  const at = el._node.p.step;
  if (ev.key === "Escape") UI.emit(id, "close");
  else if (ev.key === "ArrowRight" && at < el._node.p.steps.length - 1) UI.emit(id, "step", at + 1);
  else if (ev.key === "ArrowLeft" && at > 0) UI.emit(id, "step", at - 1);
  else if (ev.key === "Tab") {
    const btns = [...el._card.querySelectorAll("button:not([hidden])")];
    const edge = ev.shiftKey ? btns[0] : btns.at(-1);
    if (document.activeElement === edge || !el._card.contains(document.activeElement)) {
      btns[ev.shiftKey ? btns.length - 1 : 0].focus();
    } else return;
  } else return;
  ev.preventDefault();
  ev.stopPropagation();
}

function tourOpen(el) {
  const p = el._node.p;
  const step = p.steps[p.step];
  el._step = step;
  el._target = tourTarget(step.target);
  const next = tourCard(el, step, p.step, p.steps.length);
  if (!el.matches(":popover-open")) {
    el._prev = document.activeElement;
    el.showPopover();
    // removed from the tree with the tour open: the first resize/scroll/focus drops the listeners
    el._watch = () => (el.isConnected ? requestAnimationFrame(() => tourPlace(el)) : tourClose(el));
    window.addEventListener("resize", el._watch);
    window.addEventListener("scroll", el._watch, true);
    document.addEventListener("focusin", el._trap);
    document.addEventListener("keydown", el._key); // a click on the backdrop moves focus to body: the keyboard still works
  }
  el._target?.scrollIntoView({ block: "center", inline: "center", behavior: "instant" });
  tourPlace(el);
  next.focus();
}

function tourClose(el) {
  if (!el.matches(":popover-open") && el._watch === undefined) return;
  if (el.matches(":popover-open")) el.hidePopover();
  window.removeEventListener("resize", el._watch);
  window.removeEventListener("scroll", el._watch, true);
  document.removeEventListener("focusin", el._trap);
  document.removeEventListener("keydown", el._key);
  el._watch = undefined;
  if (el._prev?.isConnected) el._prev.focus();
}

function tourSync(el) {
  if (Number.isInteger(el._node.p.step)) tourOpen(el);
  else tourClose(el);
}

UI.kind("tour", {
  leaf: true,
  create(node) {
    const el = UI.h("div", "ui-tour");
    el.setAttribute("popover", "manual");
    const spot = UI.h("div", "ui-tour-spot");
    const card = UI.h("div", "ui-tour-card");
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-modal", "true");
    el.append(spot, card);
    el._node = node;
    Object.assign(el, { _spot: spot, _card: card });
    // focus that escapes the bubble (click on the backdrop, Tab) returns to it
    el._trap = (ev) => {
      if (!el.isConnected) tourClose(el);
      else if (!card.contains(ev.target)) card.querySelector("[data-primary]")?.focus();
    };
    el._key = (ev) => (el.isConnected ? tourKey(el, ev) : tourClose(el));
    // opened by the app: waits to enter the page (showPopover needs a connected element)
    requestAnimationFrame(() => el.isConnected && tourSync(el));
    return el;
  },
  update(el, prop) {
    if (prop !== "step" && prop !== "steps") return false;
    tourSync(el);
    return true;
  },
});
