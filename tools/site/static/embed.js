// The page side of the previews: each frame says how tall it is, and all of them follow the color scheme of the page
// (`data-md-color-scheme` on <body>; the system's when it has none). For a page that keeps its scheme elsewhere,
// `window.ardorPreviewTheme("light" | "dark" | "system")` sets it for every preview, open or still to load.
(() => {
  if (window.ardorPreviewTheme) return;
  const SCHEME = "data-md-color-scheme";
  const ofPage = () => {
    const scheme = document.body.getAttribute(SCHEME);
    return scheme ? (scheme === "slate" ? "dark" : "light") : "system";
  };
  let mode = ofPage();
  const frames = () => [...document.querySelectorAll("iframe[data-ardor-preview]")];
  const tell = (frame) => frame.contentWindow?.postMessage({ ardor: "theme", mode }, "*");

  window.ardorPreviewTheme = (next) => {
    mode = next;
    frames().forEach(tell);
  };
  new MutationObserver(() => window.ardorPreviewTheme(ofPage())).observe(document.body, { attributeFilter: [SCHEME] });
  window.addEventListener("message", (ev) => {
    const frame = frames().find((one) => one.contentWindow === ev.source);
    if (!frame || ev.data?.ardor !== "size") return;
    if (ev.data.first) tell(frame);
    if (ev.data.height) frame.style.height = `${Number(ev.data.height)}px`;
  });
})();
