// BlockEditor, view blocks: a component of the app between the text blocks. The children Python sends are the
// components; the `data-key` of each one is the id of the `view` block it belongs to. A child is always in the page: in
// the holder of its block, or in the hidden `el._park` while that block is not drawn (focus on another block, or gone
// from the document until Python takes the child away). Events inside a child are its own: `blocksInView` tells them.

function blocksViewBuild(el, root, body) {
  const holder = UI.h("div", "ui-block-view");
  holder.tabIndex = 0;
  holder.setAttribute("role", "group");
  holder.setAttribute("aria-label", UI.t("blocks.view_label"));
  if (!el._node.p.readonly) holder.addEventListener("keydown", (ev) => blocksPointKey(el, root, ev));
  root._view = root._focus = holder;
  body.append(holder);
}

/** What the core sees as the parent of the children (it builds, inserts, orders and carries them over a rebuild through
 * it). The key says where a child goes, so the position the core asks for is not needed. */
function blocksViewSlot(el) {
  const place = (child) => {
    const home = el._doms.get(child.dataset.key)?._view || el._park;
    if (child.parentElement !== home) home.append(child);
  };
  return {
    get children() {
      const holders = [...el._doms.values()].map((dom) => dom._view).filter(Boolean);
      return [el._park, ...holders].flatMap((box) => [...box.children]);
    },
    append: place,
    insertBefore: place,
  };
}

/** The block leaves the page: its child waits in the park. */
function blocksViewPark(el, dom) {
  if (dom._view) el._park.append(...dom._view.children);
}

/** After a draw: the children that wait go to their blocks, if these are drawn now. */
function blocksViewPlace(el) {
  if (el._park) for (const child of [...el._park.children]) el._slot.append(child); // a synced copy has no park
}

// ---------------------------------------------------------------- copies (only with `on_copy_view`: `copies_views`)

/** The blocks of `list` this editor may copy: a view only when the app copies what is behind it. */
const blocksViewCopyable = (el, list) => (el._node.p.copies_views ? list : list.filter((b) => b.type !== "view"));

/** May the view `id`, from a clipboard written by the document `doc`, be pasted? One of this document: it is in it,
 *  or it was copied or cut from it (Python then has it among the removed ones). From another editor of this app: only with
 *  `pastes_views` (the app has `on_paste_view`). */
function blocksViewKnown(el, doc, id) {
  if (!el._node.p.copies_views) return false;
  if (doc === el._undo.doc) return el._undo.views.has(id) || el._blocks.some((b) => b.id === id && b.type === "view");
  return !!el._node.p.pastes_views;
}

/** Adds to a change the source of each new view in it (`copies`: new id -> source id). */
function blocksViewSources(el, data) {
  const fresh = data.blocks.filter((p) => el._undo.copies.has(p.id) && !el._base.by.has(p.id));
  if (fresh.length) data.copies = Object.fromEntries(fresh.map((p) => [p.id, el._undo.copies.get(p.id)]));
  return data;
}

/** Adds to a change the source key of each pasted view from another editor (`pastes`: new id -> source key). */
function blocksViewPastes(el, data) {
  if (!el._undo.pastes || !el._undo.pastes.size) return data;
  const fresh = data.blocks.filter((p) => el._undo.pastes.has(p.id) && !el._base.by.has(p.id));
  if (fresh.length) data.pastes = Object.fromEntries(fresh.map((p) => [p.id, el._undo.pastes.get(p.id)]));
  return data;
}

/** The app showed another document: what was cut from the old one is gone for Python too. */
function blocksViewForget(el, incoming) {
  el._undo.views.clear();
  const here = new Set(el._blocks.map((b) => b.id));
  if (!incoming.some((b) => here.has(b.id))) el._undo.doc = Math.random().toString(36).slice(2);
}

/** Is `target` inside a component a view block of this editor holds? Then the event is not the editor's. */
function blocksInView(el, target) {
  const holder = target?.parentElement?.closest(".ui-block-view");
  return !!holder && el.contains(holder);
}

// used by other files: Biome looks at one file at a time and would flag them as unused
UI.blocksView = {
  blocksViewBuild,
  blocksViewSlot,
  blocksViewPark,
  blocksViewPlace,
  blocksViewCopyable,
  blocksViewKnown,
  blocksViewSources,
  blocksViewPastes,
  blocksViewForget,
  blocksInView,
};
