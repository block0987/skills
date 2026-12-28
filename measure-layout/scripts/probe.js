async (options = {}) => {
  const { selector = "*", limit = 2500 } = options;
  if (document.fonts) await Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 3000))]);
  const root = document.documentElement;
  const chosen = new Set();
  let truncated = false;
  for (const el of document.querySelectorAll(selector)) {
    if (chosen.size >= limit) { truncated = true; break; }
    for (let p = el; p && !chosen.has(p); p = p.parentElement) chosen.add(p);
  }
  const nodes = [];
  const byElement = new Map();
  const hidden = new Set();
  const round = v => Math.round(v * 100) / 100;
  const describe = el => {
    const name = el.localName;
    if (el.id && document.querySelectorAll("#" + CSS.escape(el.id)).length === 1)
      return "#" + CSS.escape(el.id);
    if (!el.parentElement) return name;
    let i = 1;
    for (let s = el.previousElementSibling; s; s = s.previousElementSibling) i++;
    return describe(el.parentElement) + " > " + name + ":nth-child(" + i + ")";
  };
  function baseline(el, style, box) {
    // A zero-height inline block's bottom margin edge sits on its line's baseline.
    if (!["block", "inline", "inline-block", "list-item", "table-cell", "flow-root"].includes(style.display)
        || style.writingMode !== "horizontal-tb" || el.isContentEditable
        || el.matches("input,select,textarea,option,svg *,summary,script,style")
        || el.children.length || el.getClientRects().length > 1) return null;
    const marker = document.createElement("span");
    marker.setAttribute("aria-hidden", "true");
    marker.style.cssText = "all:initial!important;display:inline-block!important;vertical-align:baseline!important;" +
      "width:0!important;height:0!important;overflow:hidden!important;line-height:0!important;font-size:0!important";
    try {
      el.appendChild(marker);
      const here = marker.getBoundingClientRect(), after = el.getBoundingClientRect();
      if (here.width || here.height || ["x", "y", "width", "height"].some(k => Math.abs(after[k]-box[k]) > .1)
          || here.y < box.top || here.y > box.bottom + 1) return null;
      return round(here.y);
    } finally { marker.remove(); }
  }
  const target = "a[href],area[href],button,input:not([type=hidden]),select,textarea,summary," +
    "[role=button],[role=link],[role=checkbox],[role=switch],[role=tab],[role=menuitem],[onclick]";
  for (const el of document.querySelectorAll("*")) {
    if (!chosen.has(el) || !(el instanceof HTMLElement)) continue;
    const s = getComputedStyle(el), b = el.getBoundingClientRect();
    if (hidden.has(el.parentElement) || s.opacity === "0" || s.display === "none") { hidden.add(el); continue; }
    if (!b.width || !b.height || s.visibility !== "visible" || s.display === "none") continue;
    let parent = el.parentElement;
    while (parent && !byElement.has(parent)) parent = parent.parentElement;
    const ancestor = byElement.get(parent);
    const transformed = !!ancestor?.transformed || s.transform !== "none"
      || ["scale", "rotate", "translate"].some(k => s[k] && s[k] !== "none");
    const text = Array.from(el.childNodes).some(n => n.nodeType === 3 && n.nodeValue.trim());
    const node = {
      id: "n" + nodes.length, selector: describe(el), parent: ancestor?.id || null, tag: el.localName,
      x: round(b.x), y: round(b.y), w: round(b.width), h: round(b.height),
      client: [el.clientWidth, el.clientHeight], scroll: [el.scrollWidth, el.scrollHeight],
      overflow: [s.overflowX, s.overflowY], position: s.position, display: s.display,
      r: [s.borderTopLeftRadius, s.borderTopRightRadius, s.borderBottomRightRadius, s.borderBottomLeftRadius],
      transformed, text, baseline: text && !transformed ? baseline(el, s, b) : null,
      font: parseFloat(s.fontSize), weight: parseInt(s.fontWeight, 10) || 400,
      color: s.color, bg: s.backgroundColor, image: s.backgroundImage !== "none",
      effects: s.opacity !== "1" || s.filter !== "none" || s.mixBlendMode !== "normal"
        || (!!s.backdropFilter && s.backdropFilter !== "none"),
      target: el.matches(target) && !el.matches(":disabled") && !el.closest("[inert]")
        && s.pointerEvents !== "none", multiline: el.getClientRects().length > 1
    };
    nodes.push(node);
    byElement.set(el, node);
  }
  return {width: root.clientWidth, height: root.clientHeight, pageWidth: root.scrollWidth,
    pageHeight: root.scrollHeight, dpr: devicePixelRatio, fontStatus: document.fonts?.status,
    truncated, nodes};
}
