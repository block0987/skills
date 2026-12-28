// Development pages only. No requests, cookies, local storage or text export.
(() => {
  "use strict";
  if (window.LayoutAudit) return;
  const describe = el => {
    const name = el.localName;
    if (el.id && document.querySelectorAll("#" + CSS.escape(el.id)).length === 1)
      return "#" + CSS.escape(el.id);
    if (!el.parentElement) return name;
    let i = 1;
    for (let s = el.previousElementSibling; s; s = s.previousElementSibling) i++;
    return describe(el.parentElement) + " > " + name + ":nth-child(" + i + ")";
  };

  const shifts = [];
  let observer, dropped = 0, status = "unsupported";
  function box(r) {
    return r && [r.x, r.y, r.width, r.height];
  }
  function collect(entries) {
    for (const e of entries) {
      if (shifts.length >= 3000) { dropped++; continue; }
      shifts.push({startTime: e.startTime, value: e.value, hadRecentInput: e.hadRecentInput,
        sources: Array.from(e.sources || [], s => ({
          selector: s.node instanceof Element && s.node.isConnected ? describe(s.node) : null,
          previous: box(s.previousRect), current: box(s.currentRect)
        }))});
    }
  }
  if (window.PerformanceObserver?.supportedEntryTypes?.includes("layout-shift")) {
    try {
      observer = new PerformanceObserver((list, _, options) => {
        dropped += options?.droppedEntriesCount || 0;
        collect(list.getEntries());
      });
      observer.observe({type: "layout-shift", buffered: true});
      status = "observed";
    } catch { status = "unavailable"; }
  }
  function readShifts() {
    if (status === "observed") collect(observer.takeRecords());
    return {shiftStatus: status, shifts: shifts.slice(), dropped, endTime: performance.now()};
  }
  async function snapshot(options = {}) {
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
    function baseline(el, style, box) {
      // A zero-height inline block's bottom margin edge sits on its line's baseline.
      if (!["block", "inline", "inline-block", "list-item", "table-cell", "flow-root"].includes(style.display)
          || style.writingMode !== "horizontal-tb" || el.isContentEditable
          || el.matches("input,select,textarea,option,svg *,summary,script,style")
          || el.children.length || el.getClientRects().length > 1) return null;
      const range = document.createRange();
      range.selectNodeContents(el);
      const lines = Array.from(range.getClientRects()).filter(r => r.width);
      if (!lines.length || lines.some(r => Math.abs(r.top - lines[0].top) > 0.5)) return null;
      const marker = document.createElement("span");
      marker.setAttribute("aria-hidden", "true");
      marker.style.cssText = "all:initial!important;display:inline-block!important;vertical-align:baseline!important;" +
        "width:0!important;height:0!important;overflow:hidden!important;line-height:0!important;font-size:0!important";
      try {
        el.appendChild(marker);
        const here = marker.getBoundingClientRect(), after = el.getBoundingClientRect();
        const now = Array.from(range.getClientRects()).filter(r => r.width);
        if (now.length !== lines.length || now.some((r,i) =>
            Math.abs(r.top-lines[i].top) > .1 || Math.abs(r.left-lines[i].left) > .1)) return null;
        if (getComputedStyle(marker).display !== "inline-block" || here.width || here.height || ["x", "y", "width", "height"].some(k => Math.abs(after[k]-box[k]) > .1)
            || here.y < box.top || here.y > box.bottom + 1) return null;
        return round(here.y);
      } finally { marker.remove(); }
    }
    const timing = readShifts();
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
        align: s.alignItems, justify: s.justifyContent, alignContent: s.alignContent, direction: s.flexDirection,
        gap: [s.columnGap, s.rowGap], writing: s.writingMode,
        padding: [s.paddingTop, s.paddingRight, s.paddingBottom, s.paddingLeft],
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
      scroll: [scrollX, scrollY], ...timing, truncated, nodes};
  }
  async function download(options) {
    const view = await snapshot(options);
    const url = URL.createObjectURL(new Blob([JSON.stringify(view)], {type: "application/json"}));
    const link = document.createElement("a");
    link.href = url;
    link.download = "layout-" + view.width + ".json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  window.LayoutAudit = {snapshot, download};
  window.addEventListener("keydown", e => {
    if (e.altKey && e.shiftKey && e.code === "KeyL" && !e.repeat) download();
  });
})();
