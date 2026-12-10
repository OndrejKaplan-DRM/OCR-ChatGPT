"use strict";

const paths = {
  compare: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M12 4v16"/>',
  scan: '<path d="M8 3H4a1 1 0 0 0-1 1v4m13-5h4a1 1 0 0 1 1 1v4M3 16v4a1 1 0 0 0 1 1h4m13-5v4a1 1 0 0 1-1 1h-4M2 12h20m-15-4h10"/>',
  export: '<path d="M12 15V3m-4 4 4-4 4 4M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/>',
  folder: '<path d="M3 7V5a1 1 0 0 1 1-1h5l2 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  folderOpen:
    '<path d="M3 10V6a2 2 0 0 1 2-2h4l2 3h7a2 2 0 0 1 2 2v1M3 10h17a1 1 0 0 1 1 1l-2 8a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1l-2-7a2 2 0 0 1 1-2z"/>',
  sliders:
    '<path d="M4 7h8m4 0h4M4 17h3m4 0h9"/><circle cx="14" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.3 8a3.1 3.1 0 0 1 5.7 1.5c0 2-3 2.4-3 4.5m0 2h.01"/>',
  plus: '<path d="M5 12h14M12 5v14"/>',
  minus: '<path d="M5 12h14"/>',
  expand: '<path d="M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5"/>',
  chevronRight: '<path d="m9 6 6 6-6 6"/>',
  chevronLeft: '<path d="m15 6-6 6 6 6"/>',
  image:
    '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="1.5"/><path d="m4 18 5-5 3 3 4-6 5 7"/>',
  document:
    '<path d="M6 3h8l4 4v13a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zm8 0v5h4M8 12h7m-7 4h6"/>',
  check: '<path d="m4 12 5 5L20 6"/>',
  alert:
    '<path d="m10.5 4-8 14a1.5 1.5 0 0 0 1.3 2h16.4a1.5 1.5 0 0 0 1.3-2l-8-14a1.7 1.7 0 0 0-3 0zM12 9v4m0 3h.01"/>',
  lines: '<path d="M4 6h16M4 12h13M4 18h15"/>',
  rotate: '<path d="M3 10a9 9 0 1 1 2 8M3 4v6h6"/>',
  shield: '<path d="m12 3 8 3v5c0 5-4 8-8 10-4-2-8-5-8-10V6z"/><path d="m8 12 3 3 5-6"/>',
  x: '<path d="m6 6 12 12M6 18 18 6"/>',
  load: '<path d="M20 12a8 8 0 1 1-8-8"/>',
  upload: '<path d="M12 16V4m-5 5 5-5 5 5M3 16v4h18v-4"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>',
};
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch],
  );
const icon = (name) =>
  '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">' + (paths[name] || "") + "</svg>";
function icons(root = document) {
  $$("i[data-icon]", root).forEach((i) => {
    i.innerHTML = icon(i.dataset.icon);
  });
}
const docMap = new Map();
const state = {
  id: null,
  page: 0,
  tab: "compare",
  line: null,
  region: null,
  zoom: 100,
  busy: "",
  languages: [],
  engines: [],
  config: { languages: "ces+eng", deskew: true, second: true },
  format: "docx",
  filter: "issues",
  fileFilter: "",
  fileType: "",
  dialog: "",
};
const current = () => docMap.get(state.id);
const result = () => current()?.results?.[state.page];
const currentPage = () => current()?.pages?.[state.page];
const currentLine = () => result()?.lines?.find((line) => String(line.id) === state.line);
const labels = { agree: "Shoda", review: "Ke kontrole", single: "Jedno čtení" };
const titles = {
  compare: ["compare", "Porovnání stránky"],
  review: ["scan", "Kontrola řádků"],
  export: ["export", "Export dokumentu"],
};
const formats = {
  docx: ["Word", "Odstavce a tabulky"],
  xlsx: ["Excel", "Tabulky a buňky"],
  txt: ["Prostý text", "Pořadí čtení a odstavce"],
  json: ["Data OCR", "Souřadnice, čtení a kontroly"],
};
function readConfig() {
  try {
    const saved = JSON.parse(localStorage.getItem("ocr-studio-options") || "{}");
    if (typeof saved.languages === "string" && /^[a-z0-9+_]+$/i.test(saved.languages))
      state.config.languages = saved.languages;
    for (const key of ["deskew", "second"])
      if (typeof saved[key] === "boolean") state.config[key] = saved[key];
  } catch {
    /* Storage is optional in private sessions. */
  }
}
function persistConfig() {
  try {
    localStorage.setItem("ocr-studio-options", JSON.stringify(state.config));
  } catch {
    /* Session settings still apply. */
  }
}
function fileURL(path) {
  try {
    const url = new URL(path, location.href);
    return url.origin === location.origin ? url.pathname + url.search : "";
  } catch {
    return "";
  }
}
function apiURL(route, params = {}) {
  const url = new URL("/api/" + route, location.href);
  for (const [k, v] of Object.entries(params)) url.searchParams.set(k, v);
  return url;
}
async function request(route, params, init) {
  const response = await fetch(apiURL(route, params), init);
  if (!response.ok) {
    const body = await response.text();
    let message = "";
    try {
      const e = JSON.parse(body);
      message = e.error || e.message || e.detail || "";
    } catch {
      /* Use HTTP status when the server returned HTML. */
    }
    throw Error(
      typeof message === "string" && message ? message : "Požadavek selhal (HTTP " + response.status + ").",
    );
  }
  return response;
}
async function json(route, params, init) {
  return (await request(route, params, init)).json();
}
function report(message = "") {
  const alert = $("#alert");
  alert.hidden = !message;
  alert.innerHTML = message
    ? "<i>" +
      icon("alert") +
      '</i><span class="message">' +
      esc(message) +
      '</span><button class="icon" data-action="dismiss" aria-label="Zavřít upozornění">' +
      icon("x") +
      "</button>"
    : "";
}
function announce(message) {
  $("#live").textContent = message;
}
function num(n) {
  return Number(n).toLocaleString("cs-CZ", { maximumFractionDigits: 2 });
}
function statusText(status) {
  return labels[status] || labels.review;
}
function nameParts(name) {
  const n = String(name || "Dokument")
    .split(/[\\/]/)
    .at(-1);
  const pos = n.lastIndexOf(".");
  return pos > 0 ? [n.slice(0, pos), n.slice(pos + 1).toUpperCase()] : [n, ""];
}
function addDoc(data, relative = "", sample = false) {
  if (!data?.id || !data.pages?.length) throw Error("Dokument nemá čitelné stránky.");
  data.relative = relative;
  data.sample = sample;
  if (!Array.isArray(data.results)) data.results = data.pages.map(() => null);
  docMap.set(data.id, data);
}
function setDoc(id) {
  if (!docMap.has(id)) return;
  state.id = id;
  state.page = 0;
  state.line = null;
  state.region = null;
  state.zoom = 100;
  state.tab = "compare";
  report();
  render();
}
function setTab(tab) {
  if (!titles[tab]) return;
  state.tab = tab;
  render();
}
function setBusy(label) {
  state.busy = label;
  render();
}
function checkedStatus(r) {
  return Number.isFinite(r?.rotation) ? num(r.rotation) + "°" : "–";
}
function placeholder(sym, title, text, action = "", caption = "") {
  return (
    '<div class="placeholder"><i>' +
    icon(sym) +
    "</i><strong>" +
    esc(title) +
    "</strong>" +
    (text ? "<p>" + esc(text) + "</p>" : "") +
    (action
      ? '<button class="button small" data-action="' +
        action +
        '" ' +
        (state.busy ? "disabled" : "") +
        ">" +
        esc(caption) +
        "</button>"
      : "") +
    "</div>"
  );
}
function metaItem(s) {
  return '<span class="meta-part">' + esc(s) + "</span>";
}
function renderHeader() {
  const doc = current(),
    page = currentPage(),
    r = result(),
    [name, ext] = nameParts(doc?.name);
  $("#doc-name").textContent = doc ? name : "Pracovní plocha";
  $("#crumb-file").textContent = doc ? doc.name : "Pracovní plocha";
  const meta = [];
  if (doc?.sample) meta.push('<span class="pill">Ukázkový dokument</span>');
  if (ext) meta.push(metaItem(ext));
  if (page) meta.push(metaItem(num(page.width) + " × " + num(page.height) + " px"));
  if (doc) meta.push(metaItem("Strana " + (state.page + 1) + " z " + doc.pages.length));
  $("#doc-meta").innerHTML = meta.join("");
  const count = (r?.lines || []).filter((l) => l.status !== "agree").length;
  $("#review-count").hidden = !count;
  $("#review-count").textContent = count;
  $$("[data-tab]").forEach((b) => {
    const active = b.dataset.tab === state.tab;
    if (active) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
    if (b.classList.contains("rail-action")) b.classList.toggle("active", active);
  });
  const button = $("#recognize");
  button.disabled = !doc || !!state.busy;
  button.innerHTML =
    (state.busy ? '<i class="spin">' + icon("load") + "</i>" : icon("scan")) +
    esc(state.busy || "Rozpoznat");
  $$("[data-action=open]").forEach((b) => {
    b.disabled = !!state.busy;
  });
  $("#surface").setAttribute("aria-label", titles[state.tab][1]);
  $("#view-title").textContent = titles[state.tab][1];
  $("#view-icon").innerHTML = icon(titles[state.tab][0]);
  $("#page-status").textContent = doc ? state.page + 1 + " / " + doc.pages.length : "– / –";
  $("[data-action=prev-page]").disabled = !doc || state.page === 0;
  $("[data-action=next-page]").disabled = !doc || state.page + 1 >= doc.pages.length;
  $(".document-tools").hidden = state.tab === "export";
  $("#zoom-tools").hidden = state.tab !== "compare";
  $("#zoom-value").textContent = state.zoom + " %";
  $("[data-action=larger]").disabled = !page || state.zoom >= 400;
  $("[data-action=smaller]").disabled = !page || state.zoom <= 50;
  const engineLabel = r?.engines?.length ? r.engines.join(" + ") : "";
  $("#engine-status").textContent = engineLabel;
}
function stat(label, value, type, sym, action = "") {
  const tag = action ? "button" : "div";
  return (
    "<" +
    tag +
    ' class="stat ' +
    type +
    '"' +
    (action ? ' data-action="' + action + '"' : "") +
    "><i>" +
    icon(sym) +
    "</i><div><b>" +
    esc(value) +
    "</b><span>" +
    esc(label) +
    "</span></div></" +
    tag +
    ">"
  );
}
function summary(r) {
  const lines = r?.lines || [],
    agreed = lines.filter((l) => l.status === "agree").length;
  return (
    '<div class="summary">' +
    stat("Řádky na stránce", r ? num(lines.length) : "–", "", "lines") +
    stat("Shodné čtení", r ? num(agreed) : "–", "green", "check") +
    stat("Řádky ke kontrole", r ? num(lines.length - agreed) : "–", "amber", "alert", "issues") +
    stat("Korekce náklonu", checkedStatus(r), "", "rotate") +
    "</div>"
  );
}
function normalizedBox(box, w, h) {
  if (!Array.isArray(box) || box.length !== 4 || !box.every(Number.isFinite)) return null;
  const [x0, y0, x1, y1] = box;
  const x = Math.max(0, Math.min(x0, w)),
    y = Math.max(0, Math.min(y0, h));
  const ww = Math.min(x1, w) - x,
    hh = Math.min(y1, h) - y;
  return ww > 0 && hh > 0 ? [x, y, ww, hh] : null;
}
function svgTag(name, attrs, content) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, String(value));
  if (content != null) el.textContent = content;
  return el;
}
function renderDrawing(paper, r, page) {
  const w = page.width,
    h = page.height;
  const svg = svgTag("svg", { class: "page-svg", viewBox: "0 0 " + w + " " + h, "aria-hidden": "true" });
  const tableGroup = svgTag("g", {
    stroke: "#75847c",
    "stroke-width": Math.max(0.6, w / 1200),
    fill: "none",
  });
  for (const table of r.tables || []) {
    const box = normalizedBox(table.layout_box || table.box, w, h);
    if (!box) continue;
    const [x, y, bw, bh] = box;
    tableGroup.append(svgTag("rect", { x, y, width: bw, height: bh }));
    for (const val of table.x_edges || [])
      if (Number.isFinite(val) && val > x && val < x + bw)
        tableGroup.append(svgTag("line", { x1: val, y1: y, x2: val, y2: y + bh }));
    for (const val of table.y_edges || [])
      if (Number.isFinite(val) && val > y && val < y + bh)
        tableGroup.append(svgTag("line", { x1: x, y1: val, x2: x + bw, y2: val }));
  }
  svg.append(tableGroup);
  const metrics = document.createElement("canvas").getContext("2d");
  metrics.font = "100px Arial";
  const textGroup = svgTag("g", { "font-family": "Arial, sans-serif", fill: "#27352f" });
  for (const line of r.lines || []) {
    const words = Array.isArray(line.words) && line.words.length ? line.words : [line];
    for (const item of words) {
      const box = normalizedBox(item.layout_box || item.box, w, h);
      if (!box || !item.text?.trim()) continue;
      const [x, y, ww, hh] = box;
      const m = metrics.measureText(item.text);
      const ascent = m.actualBoundingBoxAscent,
        descent = m.actualBoundingBoxDescent;
      const fontSize = (hh * 100) / Math.max(50, ascent + descent);
      const baseline = y + hh - (fontSize * descent) / 100;
      textGroup.append(
        svgTag(
          "text",
          { x, y: baseline, "font-size": fontSize, textLength: ww, lengthAdjust: "spacingAndGlyphs" },
          item.text,
        ),
      );
    }
  }
  svg.append(textGroup);
  paper.append(svg);
}
function renderOverlay(paper, r, page, source) {
  const map = document.createElement("div");
  map.className = "map";
  for (const line of r.lines || []) {
    const box = normalizedBox(source ? line.box : line.layout_box || line.box, page.width, page.height);
    if (!box) continue;
    const [x, y, w, h] = box;
    const b = document.createElement("button"),
      id = String(line.id);
    b.className = "line-box " + (labels[line.status] ? line.status : "review");
    b.classList.toggle("current", id === state.line);
    b.dataset.line = id;
    b.tabIndex = !source && id === (state.line ?? String(r.lines[0]?.id)) ? 0 : -1;
    b.setAttribute("aria-label", statusText(line.status) + " – " + line.text);
    b.title = line.text;
    b.style.left = (x / page.width) * 100 + "%";
    b.style.top = (y / page.height) * 100 + "%";
    b.style.width = (w / page.width) * 100 + "%";
    b.style.height = (h / page.height) * 100 + "%";
    map.append(b);
  }
  for (const [i, region] of (r.regions || []).entries()) {
    const box = normalizedBox(
      source ? region.box : region.layout_box || region.box,
      page.width,
      page.height,
    );
    if (!box || region.type !== "untranscribed") continue;
    const [x, y, w, h] = box;
    const b = document.createElement("button");
    b.className = "region-box";
    b.classList.toggle("current", state.region === i);
    b.dataset.region = i;
    b.tabIndex = source ? -1 : 0;
    b.title = "Obrazová oblast bez přepisu";
    b.setAttribute("aria-label", b.title);
    b.style.left = (x / page.width) * 100 + "%";
    b.style.top = (y / page.height) * 100 + "%";
    b.style.width = (w / page.width) * 100 + "%";
    b.style.height = (h / page.height) * 100 + "%";
    map.prepend(b);
  }
  paper.append(map);
}
function paperFor(el, page, r, isSource) {
  const padder = document.createElement("div");
  padder.className = "padder";
  const paper = document.createElement("div");
  paper.className = "paper";
  const size =
    !isSource && r?.layout_width && r?.layout_height
      ? { width: r.layout_width, height: r.layout_height }
      : page;
  paper.style.aspectRatio = size.width + "/" + size.height;
  paper.style.width = state.zoom + "%";
  if (isSource) {
    paper.append(sourceImage(page));
  } else renderDrawing(paper, r, size);
  if (r) renderOverlay(paper, r, size, isSource);
  padder.append(paper);
  el.append(padder);
}
function renderCompare() {
  const page = currentPage(),
    r = result(),
    view = $("#view");
  if (!page) {
    view.innerHTML = placeholder(
      "folderOpen",
      state.busy || "Otevřete první dokument",
      "Vyberte soubor nebo jej přetáhněte na pracovní plochu.",
      "open",
      "Vybrat soubor",
    );
    return;
  }
  const ext = nameParts(current().name)[1];
  const issues = (r?.lines || []).filter((l) => l.status !== "agree").length;
  const tag = r
    ? issues
      ? '<span class="panel-tag warn key">Ke kontrole</span>'
      : '<span class="panel-tag good">Rozpoznáno</span>'
    : '<span class="panel-tag">Čeká na OCR</span>';
  const head = (sym, title, tagText) =>
    '<div class="panel-head"><span class="panel-title"><i>' +
    icon(sym) +
    "</i>" +
    title +
    "</span>" +
    tagText +
    "</div>";
  view.innerHTML =
    '<div class="compare"><section class="panel source" aria-label="Zdroj">' +
    head("image", "Předloha", '<span class="panel-tag mono">' + esc(ext) + "</span>") +
    '<div class="scroller"></div></section><section class="panel output" aria-label="Výstup">' +
    head("document", "Výsledek OCR", tag) +
    '<div class="scroller"></div></section></div>' +
    summary(r);
  const left = $(".source .scroller"),
    right = $(".output .scroller");
  paperFor(left, page, r, true);
  if (r) paperFor(right, page, r, false);
  else
    right.innerHTML = placeholder(
      "scan",
      state.busy || "Stránka čeká na rozpoznání",
      "Spusťte OCR pro porovnání řádků se zdrojem.",
      state.busy ? "" : "recognize",
      "Rozpoznat stránku",
    );
  if (r) synchronizeScroll(left, right, r, page);
}
// Keep the centre of the viewed source area in the comparison pane after deskew.
function synchronizeScroll(left, right, r, page) {
  const mirrored = new WeakMap();
  const upright =
    r.layout_width && r.layout_height ? { width: r.layout_width, height: r.layout_height } : page;
  for (const [from, to] of [
    [left, right],
    [right, left],
  ]) {
    from.addEventListener(
      "scroll",
      () => {
        const expected = mirrored.get(from);
        if (
          expected &&
          Math.abs(from.scrollLeft - expected.x) < 1 &&
          Math.abs(from.scrollTop - expected.y) < 1
        )
          return;
        mirrored.delete(from);
        let x = from.scrollLeft,
          y = from.scrollTop;
        if (r.rotation && r.layout_width && r.layout_height) {
          const [start, end] = from === left ? [page, upright] : [upright, page];
          const angle = ((r.rotation * Math.PI) / 180) * (from === left ? 1 : -1);
          const a = from.getBoundingClientRect(),
            b = to.getBoundingClientRect();
          const source = $(".paper", from).getBoundingClientRect(),
            target = $(".paper", to).getBoundingClientRect();
          const u = ((a.left + from.clientWidth / 2 - source.left) / source.width - 0.5) * start.width;
          const v = ((a.top + from.clientHeight / 2 - source.top) / source.height - 0.5) * start.height;
          const outX = (Math.cos(angle) * u + Math.sin(angle) * v) / end.width + 0.5;
          const outY = (-Math.sin(angle) * u + Math.cos(angle) * v) / end.height + 0.5;
          x = to.scrollLeft + target.left - b.left + target.width * outX - to.clientWidth / 2;
          y = to.scrollTop + target.top - b.top + target.height * outY - to.clientHeight / 2;
        }
        to.scrollTo(x, y);
        mirrored.set(to, { x: to.scrollLeft, y: to.scrollTop });
      },
      { passive: true },
    );
  }
}
function visibleLines() {
  const lines = result()?.lines || [];
  return state.filter === "issues" ? lines.filter((l) => l.status !== "agree") : lines;
}
function renderReview() {
  const r = result(),
    view = $("#view");
  if (!r) {
    view.innerHTML = placeholder(
      "scan",
      "Chybí výsledek rozpoznání",
      "Pro kontrolu čtení otevřete a rozpoznejte stránku.",
      current() ? "recognize" : "open",
      current() ? "Rozpoznat stránku" : "Otevřít dokument",
    );
    return;
  }
  const lines = visibleLines();
  const warnings = r.warnings?.length
    ? '<div class="warnings">' + r.warnings.map((x) => "<p>" + esc(x) + "</p>").join("") + "</div>"
    : "";
  const row = (l, i) =>
    '<button class="review-row' +
    (String(l.id) === state.line ? " current" : "") +
    '" data-line="' +
    esc(l.id) +
    '"><span class="line-index">' +
    String(i + 1).padStart(2, "0") +
    '</span><span class="line-preview">' +
    esc(l.text || l.alternative || "Prázdný řádek") +
    '</span><span class="row-count">' +
    esc(l.char_count) +
    ' zn.</span><span class="status-label ' +
    (labels[l.status] ? l.status : "review") +
    '">' +
    esc(statusText(l.status)) +
    "</span></button>";
  const list = lines.length
    ? '<div class="review-list">' +
      r.lines.map((l, i) => (state.filter === "issues" && l.status === "agree" ? "" : row(l, i))).join("") +
      "</div>"
    : placeholder(
        "check",
        r.lines?.length ? "Žádné označené řádky" : "Žádný rozpoznaný řádek",
        r.lines?.length
          ? "Všechna porovnaná čtení se shodují."
          : "Zkontrolujte prázdné nebo obtížně čitelné části předlohy.",
      );
  view.innerHTML =
    '<div class="review-wrap">' +
    warnings +
    '<div class="review-toolbar"><label>Zobrazit <select class="select" id="line-filter"><option value="issues">Řádky ke kontrole</option><option value="all">Všechny řádky</option></select></label><span class="panel-tag">' +
    num(lines.length) +
    " / " +
    num(r.lines.length) +
    "</span></div>" +
    list +
    "</div>";
  $("#line-filter").value = state.filter;
}
function renderExport() {
  const doc = current(),
    view = $("#view");
  if (!doc) {
    view.innerHTML = placeholder("folderOpen", "Chybí dokument", "", "open", "Otevřít dokument");
    return;
  }
  const count = doc.pages.filter((_, i) => doc.results[i]).length;
  const complete = count === doc.pages.length;
  const opts = Object.entries(formats)
    .map(
      ([ext, [name, description]]) =>
        '<label class="format"><input type="radio" name="format" value="' +
        ext +
        '"' +
        (state.format === ext ? " checked" : "") +
        "><span><b>" +
        name +
        " (." +
        ext +
        ")</b><small>" +
        description +
        "</small></span></label>",
    )
    .join("");
  view.innerHTML =
    '<div class="export-wrap"><p>' +
    (complete
      ? "Rozpoznané stránky budou uloženy do jednoho souboru."
      : "Před exportem celého dokumentu je potřeba rozpoznat všechny stránky.") +
    " Zpracované stránky: " +
    count +
    " / " +
    doc.pages.length +
    '.</p><div class="formats">' +
    opts +
    '</div><div class="inline-actions"><button class="button primary" data-action="' +
    (complete ? "download" : "recognize-all") +
    '" ' +
    (state.busy ? "disabled" : "") +
    ">" +
    icon(complete ? "download" : "scan") +
    (complete ? "Stáhnout soubor" : "Rozpoznat zbývající stránky") +
    "</button></div></div>";
}
let sourceCache = null;
function sourceImage(page) {
  if (sourceCache?.page !== page || (sourceCache.image.complete && !sourceCache.image.naturalWidth)) {
    const image = new Image();
    image.className = "source-image";
    image.alt = "Původní strana " + (state.page + 1);
    image.src = fileURL(page.image);
    sourceCache = { page, image };
  }
  return sourceCache.image;
}
function cropPanel(line) {
  const words = line.words || [];
  const numeric = words.findIndex(
    (word, i) =>
      /^[−–—-]\s*\d/u.test(word.text) ||
      (/^[−–—-]$/u.test(word.text) && /^\d/u.test(words[i + 1]?.text || "")),
  );
  const options =
    words.length > 1
      ? '<select id="crop-target" aria-label="Oblast výřezu"><option value="-1">Celý řádek</option>' +
        words
          .map(
            (w, i) =>
              '<option value="' +
              i +
              '"' +
              (numeric === i ? " selected" : "") +
              ">" +
              esc(w.text) +
              "</option>",
          )
          .join("") +
        "</select>"
      : "";
  return (
    '<section class="crop"><div class="crop-title"><small>Výřez předlohy</small>' +
    options +
    '</div><div class="crop-scroll"><canvas id="source-crop" role="img" aria-label="Původní obraz vybraného textu"></canvas></div></section>'
  );
}
async function drawCrop() {
  const line = currentLine(),
    page = currentPage(),
    canvas = $("#source-crop");
  if (!line || !page || !canvas) return;
  const image = sourceImage(page),
    index = Number($("#crop-target")?.value ?? -1);
  const target = line.words?.[index];
  let selected = target?.box || line.box;
  if (target && /^[−–—-]$/u.test(target.text) && line.words[index + 1]) {
    const next = line.words[index + 1].box;
    selected = [
      Math.min(selected[0], next[0]),
      Math.min(selected[1], next[1]),
      Math.max(selected[2], next[2]),
      Math.max(selected[3], next[3]),
    ];
  }
  const b = normalizedBox(selected, page.width, page.height);
  if (!b) return;
  const [x, y, w, h] = b,
    border = Math.max(3, Math.round(h * 0.2));
  const x0 = Math.max(0, Math.floor(x) - border),
    y0 = Math.max(0, Math.floor(y) - border);
  const width = Math.min(page.width, Math.ceil(x + w) + border) - x0;
  const height = Math.min(page.height, Math.ceil(y + h) + border) - y0;
  try {
    await image.decode();
    if (!canvas.isConnected || Number($("#crop-target")?.value ?? -1) !== index) return;
    canvas.width = width;
    canvas.height = height;
    canvas.getContext("2d").drawImage(image, x0, y0, width, height, 0, 0, width, height);
    canvas.dataset.ready = "true";
    canvas.dataset.sourceBox = [x0, y0, width, height].join(",");
  } catch {
    if (canvas.isConnected) canvas.parentElement.textContent = "Výřez se nepodařilo načíst.";
  }
}
function markedText(txt, ranges, alternative) {
  if (txt == null) return "Čtení není k dispozici.";
  const chars = Array.from(txt);
  let html = "",
    cursor = 0;
  for (const range of ranges || []) {
    const start = range[alternative ? "alternative_start" : "start"];
    const end = range[alternative ? "alternative_end" : "end"];
    if (
      !Number.isInteger(start) ||
      !Number.isInteger(end) ||
      start < cursor ||
      end <= start ||
      end > chars.length
    )
      continue;
    html +=
      esc(chars.slice(cursor, start).join("")) +
      "<mark>" +
      esc(chars.slice(start, end).join("")) +
      "</mark>";
    cursor = end;
  }
  return html + esc(chars.slice(cursor).join(""));
}
function evidence(name, count, txt, ranges, alternative = false) {
  return (
    "<section><small>" +
    esc(name) +
    (count == null ? "" : " · Počet znaků " + esc(count)) +
    "</small><p>" +
    markedText(txt, ranges, alternative) +
    "</p></section>"
  );
}
function renderInspector() {
  const l = currentLine(),
    el = $("#inspector");
  const region = result()?.regions?.[state.region];
  if (state.region != null && region && state.tab === "compare") {
    el.innerHTML =
      '<section class="inspector"><header><strong>Obrazová oblast bez přepisu</strong><button class="icon" data-action="unselect" aria-label="Zavřít detail">' +
      icon("x") +
      '</button></header><p class="reasons">V označené části předlohy zůstala kresba bez textového přepisu. Ověřte, zda obsahuje důležitý údaj, razítko nebo podpis.</p></section>';
    return;
  }
  if (!l || state.tab === "export") {
    el.replaceChildren();
    return;
  }
  const r = result(),
    i = r.lines.findIndex((x) => String(x.id) === state.line);
  el.innerHTML =
    '<section class="inspector" aria-label="Detail řádku"><header><strong>Řádek ' +
    (i + 1) +
    ' <span class="status-label ' +
    (labels[l.status] ? l.status : "review") +
    '">' +
    esc(statusText(l.status)) +
    '</span></strong><div class="inline-actions">' +
    (state.tab === "review"
      ? '<button class="button small" data-action="show-on-page">' +
        icon("compare") +
        "Najít na stránce</button>"
      : "") +
    '<button class="icon" data-action="unselect" aria-label="Zavřít detail" title="Zavřít detail">' +
    icon("x") +
    '</button></div></header><div class="evidence">' +
    cropPanel(l) +
    evidence(
      r.engines?.[l.source === "secondary" ? 1 : 0] || "Výstup OCR",
      l.char_count,
      l.text,
      l.differences,
    ) +
    evidence(
      r.engines?.[l.source === "secondary" ? 0 : 1] || "Druhé čtení",
      l.alternative_count,
      l.alternative,
      l.differences,
      true,
    ) +
    "</div>" +
    (l.reasons?.length ? '<p class="reasons">' + esc(l.reasons.join(" · ")) + "</p>" : "") +
    "</section>";
  drawCrop();
}
function render() {
  renderHeader();
  if (state.tab === "compare") renderCompare();
  if (state.tab === "review") renderReview();
  if (state.tab === "export") renderExport();
  renderInspector();
}
function selectLine(id, focus = false) {
  state.line = id == null ? null : String(id);
  state.region = null;
  $$(".region-box.current").forEach((b) => b.classList.remove("current"));
  $$("[data-line]").forEach((b) => {
    const active = b.dataset.line === state.line;
    b.classList.toggle("current", active);
    if (b.classList.contains("line-box") && b.closest(".output"))
      b.tabIndex = active || (!state.line && b.dataset.line === String(result()?.lines?.[0]?.id)) ? 0 : -1;
  });
  renderInspector();
  if (focus) revealLine();
}
function revealLine() {
  const line = $(".output .line-box.current");
  if (!line) return;
  const panel = line.closest(".scroller"),
    p = panel.getBoundingClientRect(),
    l = line.getBoundingClientRect();
  panel.scrollTop += l.top - p.top - (p.height - l.height) / 2;
  panel.scrollLeft += l.left - p.left - (p.width - l.width) / 2;
  line.focus({ preventScroll: true });
}
function changePage(delta) {
  const idx = state.page + delta;
  if (!current() || idx < 0 || idx >= current().pages.length) return;
  state.page = idx;
  state.line = null;
  state.region = null;
  render();
  announce("Strana " + (idx + 1));
}
function zoom(delta) {
  const s = $(".source .scroller");
  const x = s?.scrollLeft || 0,
    y = s?.scrollTop || 0,
    old = state.zoom;
  const steps = [50, 75, 100, 125, 150, 200, 300, 400];
  state.zoom =
    delta === 0 ? 100 : steps[Math.min(steps.length - 1, Math.max(0, steps.indexOf(old) + delta))];
  render();
  const panel = $(".source .scroller");
  if (panel) {
    panel.scrollLeft = (x * state.zoom) / old;
    panel.scrollTop = (y * state.zoom) / old;
  }
}
async function recognize(all = false) {
  const doc = current();
  if (!doc || state.busy) return;
  const options = { ...state.config };
  const pages = all ? doc.pages.map((_, i) => i).filter((i) => !doc.results[i]) : [state.page];
  report();
  try {
    for (const index of pages) {
      setBusy("Rozpoznávám " + (index + 1) + " / " + doc.pages.length);
      const data = await json(
        "recognize",
        {
          id: doc.id,
          page: index,
          languages: options.languages,
          deskew: Number(options.deskew),
          second: Number(options.second),
        },
        { method: "POST" },
      );
      doc.results[index] = data;
      if (state.id === doc.id && index === state.page) {
        state.line = null;
        state.region = null;
      }
    }
    announce("Rozpoznání dokončeno");
  } finally {
    setBusy("");
  }
}
async function download() {
  const doc = current();
  if (!doc || state.busy) return;
  const ext = state.format;
  setBusy("Exportuji");
  try {
    const response = await request("export", { id: doc.id, format: ext });
    const url = URL.createObjectURL(await response.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = nameParts(doc.name)[0] + "." + ext;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30_000);
    announce("Export dokončen");
  } finally {
    setBusy("");
  }
}
const supported = /\.(pdf|jpe?g|png|tiff?|bmp|webp)$/i;
async function importFiles(files, folder = false) {
  if (state.busy) return;
  const valid = folder ? [...files].filter((f) => supported.test(f.name)) : [...files];
  if (!valid.length) {
    if (files.length) report("Složka neobsahuje podporované dokumenty.");
    return;
  }
  closeDialog();
  report();
  const errors = [],
    added = [];
  try {
    for (const [i, file] of valid.entries()) {
      setBusy("Otevírám " + (i + 1) + " / " + valid.length);
      try {
        const data = await json(
          "import",
          { filename: file.name },
          { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file },
        );
        addDoc(data, file.webkitRelativePath || "");
        added.push(data.id);
      } catch (e) {
        errors.push(file.name + " – " + e.message);
      }
    }
    if (added.length) setDoc(added[0]);
    if (added.length > 1) showDialog("files");
    if (errors.length) report(errors.join(" · "));
  } finally {
    setBusy("");
  }
}
function explorerTree() {
  const root = { dirs: new Map(), docs: [] },
    query = state.fileFilter.toLocaleLowerCase("cs");
  for (const doc of docMap.values()) {
    if (state.fileType === "pdf" && nameParts(doc.name)[1] !== "PDF") continue;
    if (query && !(doc.relative || doc.name).toLocaleLowerCase("cs").includes(query)) continue;
    let node = root;
    for (const segment of doc.relative.split("/").slice(0, -1).filter(Boolean)) {
      if (!node.dirs.has(segment)) node.dirs.set(segment, { dirs: new Map(), docs: [] });
      node = node.dirs.get(segment);
    }
    node.docs.push(doc);
  }
  function draw(node) {
    return (
      [...node.dirs.entries()]
        .sort(([a], [b]) => a.localeCompare(b, "cs"))
        .map(
          ([k, v]) =>
            '<details class="folder-group" open><summary>' + esc(k) + "</summary>" + draw(v) + "</details>",
        )
        .join("") +
      node.docs
        .map(
          (d) =>
            '<div class="file-entry"><button class="file-item' +
            (d.id === state.id ? " current" : "") +
            '" data-doc="' +
            esc(d.id) +
            '"><img alt="" loading="lazy" src="' +
            esc(fileURL(d.pages[0].image)) +
            '"><span>' +
            esc(d.name) +
            (d.sample ? " · Ukázka" : "") +
            "</span></button>" +
            (d.sample
              ? ""
              : '<button class="icon" data-close-doc="' +
                esc(d.id) +
                '" aria-label="Zavřít dokument ' +
                esc(d.name) +
                '" title="Zavřít dokument"' +
                (state.busy ? " disabled" : "") +
                ">" +
                icon("x") +
                "</button>") +
            "</div>",
        )
        .join("")
    );
  }
  return draw(root) || "<p>Žádný odpovídající dokument.</p>";
}
async function closeDoc(id) {
  const doc = docMap.get(id);
  if (!doc || doc.sample || state.busy) return;
  await json("forget", { id }, { method: "POST" });
  docMap.delete(id);
  if (state.id === id) {
    const next = docMap.keys().next().value;
    if (next) setDoc(next);
    else {
      state.id = null;
      state.line = null;
      state.region = null;
      state.page = 0;
      render();
    }
  }
  showDialog("files");
}
function closeDialog() {
  const d = $("#dialog");
  if (d.open) d.close();
  state.dialog = "";
}
function showDialog(kind) {
  const d = $("#dialog");
  state.dialog = kind;
  let title = "",
    body = "";
  if (kind === "files") {
    title = "Průzkumník dokumentů";
    body =
      '<div class="inline-actions"><button class="button" data-action="open">' +
      icon("folderOpen") +
      'Otevřít soubory</button><button class="button" data-action="open-folder">' +
      icon("folder") +
      'Otevřít složku</button></div><div class="file-controls"><input class="search" id="file-filter" type="search" aria-label="Hledat soubor" placeholder="Hledat soubor…" value="' +
      esc(state.fileFilter) +
      '"><select class="select" id="type-filter" aria-label="Formát souboru"><option value="">Všechny formáty</option><option value="pdf">Pouze PDF</option></select></div><div class="file-list">' +
      explorerTree() +
      "</div>";
  } else if (kind === "settings") {
    title = "Nastavení rozpoznání";
    const choices = [
      ...new Set([
        state.config.languages,
        ...(state.languages.includes("ces") && state.languages.includes("eng") ? ["ces+eng"] : []),
        ...state.languages.filter((l) => l !== "osd"),
      ]),
    ];
    const names = { ces: "Čeština", eng: "Angličtina", "ces+eng": "Čeština a angličtina" };
    body =
      '<label class="settings-row">Jazyk Tesseractu<select class="select" id="lang">' +
      choices
        .map(
          (l) =>
            '<option value="' +
            esc(l) +
            '"' +
            (state.config.languages === l ? " selected" : "") +
            ">" +
            esc(names[l] || l) +
            "</option>",
        )
        .join("") +
      '</select></label><label class="settings-row">Porovnat s druhým OCR<input id="second" type="checkbox"' +
      (state.config.second ? " checked" : "") +
      '></label><label class="settings-row">Prověřit vyrovnání řádků<input id="deskew" type="checkbox"' +
      (state.config.deskew ? " checked" : "") +
      "></label><p>Změny se použijí při dalším rozpoznání.</p>";
    if (state.engines.length) body += "<p>Dostupné metody: " + esc(state.engines.join(", ")) + ".</p>";
  } else {
    title = "Nápověda";
    body =
      '<ul class="help-list"><li>Otevřete obrázek nebo PDF. Více souborů můžete přetáhnout na pracovní plochu.</li><li>Po rozpoznání vyberte řádek. Oba panely označí stejné místo a pod dokumentem uvidíte čtení a počet znaků.</li><li>V Kontrole najdete také řádky s jediným čtením. Shoda dvou metod sama o sobě nezaručuje správnost.</li><li>Zkratky Alt+1, Alt+2 a Alt+3 přepínají pracovní režimy. Šipky nahoru a dolů procházejí vybrané řádky.</li></ul>';
  }
  $("#dialog-content").innerHTML =
    '<div class="dialog-head"><h2 id="dialog-title">' +
    title +
    '</h2><button class="icon" data-action="close-dialog" aria-label="Zavřít">' +
    icon("x") +
    '</button></div><div class="dialog-body">' +
    body +
    "</div>";
  d.setAttribute("aria-labelledby", "dialog-title");
  if ($("#type-filter")) $("#type-filter").value = state.fileType;
  if (!d.open) d.showModal();
}
const actions = {
  files: () => showDialog("files"),
  settings: () => showDialog("settings"),
  help: () => showDialog("help"),
  open: () => $("#file-picker").click(),
  "open-folder": () => $("#folder-picker").click(),
  "close-dialog": closeDialog,
  "prev-page": () => changePage(-1),
  "next-page": () => changePage(1),
  larger: () => zoom(1),
  smaller: () => zoom(-1),
  fit: () => zoom(0),
  recognize: () => recognize(),
  "recognize-all": () => recognize(true),
  download,
  dismiss: () => report(),
  issues: () => {
    state.filter = "issues";
    setTab("review");
  },
  unselect: () => selectLine(null),
  "show-on-page": () => {
    setTab("compare");
    revealLine();
  },
};
document.addEventListener("click", (event) => {
  const b = event.target.closest("button");
  if (!b || b.disabled) return;
  if (b.dataset.tab) {
    setTab(b.dataset.tab);
    return;
  }
  if (b.dataset.closeDoc) {
    closeDoc(b.dataset.closeDoc).catch((e) => {
      closeDialog();
      report(e.message);
    });
    return;
  }
  if (b.dataset.doc) {
    closeDialog();
    setDoc(b.dataset.doc);
    return;
  }
  if (b.dataset.region != null) {
    selectLine(null);
    state.region = Number(b.dataset.region);
    $$(".region-box").forEach((el) =>
      el.classList.toggle("current", el.dataset.region === b.dataset.region),
    );
    renderInspector();
    return;
  }
  if (b.dataset.line != null) {
    selectLine(b.dataset.line);
    return;
  }
  const action = actions[b.dataset.action];
  if (action)
    Promise.resolve()
      .then(action)
      .catch((e) => report(e.message));
});
document.addEventListener("change", (event) => {
  const el = event.target;
  if (el.id === "file-picker" || el.id === "folder-picker") {
    const files = [...el.files];
    el.value = "";
    importFiles(files, el.id === "folder-picker").catch((e) => report(e.message));
    return;
  }
  if (el.id === "type-filter") {
    state.fileType = el.value;
    $(".file-list").innerHTML = explorerTree();
  }
  if (el.id === "crop-target") drawCrop();
  if (el.id === "line-filter") {
    state.filter = el.value;
    state.line = null;
    render();
  }
  if (el.name === "format") state.format = el.value;
  if (el.id === "lang") {
    state.config.languages = el.value;
    persistConfig();
  }
  if (el.id === "second" || el.id === "deskew") {
    state.config[el.id] = el.checked;
    persistConfig();
  }
});
document.addEventListener("input", (event) => {
  if (event.target.id === "file-filter") {
    state.fileFilter = event.target.value;
    $(".file-list").innerHTML = explorerTree();
  }
});
document.addEventListener("keydown", (event) => {
  if ($("#dialog").open || event.target.closest("input,textarea,select")) return;
  if (event.altKey && ["1", "2", "3"].includes(event.key)) {
    event.preventDefault();
    setTab(["compare", "review", "export"][Number(event.key) - 1]);
    return;
  }
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "o") {
    event.preventDefault();
    if (!state.busy) actions.open();
    return;
  }
  if (event.key === "Escape") selectLine(null);
  if (!event.target.closest("[data-line]") || !["ArrowUp", "ArrowDown"].includes(event.key)) return;
  const lines = state.tab === "review" ? visibleLines() : result()?.lines || [];
  const i = lines.findIndex(
    (l) => String(l.id) === (state.line ?? event.target.closest("[data-line]").dataset.line),
  );
  const l = lines[i + (event.key === "ArrowDown" ? 1 : -1)];
  if (l) {
    event.preventDefault();
    selectLine(l.id, state.tab === "compare");
    if (state.tab === "review") $(".review-row.current")?.focus();
  }
});
$("#dialog").addEventListener("click", (event) => {
  if (event.target === $("#dialog")) closeDialog();
});
let dragDepth = 0;
for (const type of ["dragenter", "dragover", "dragleave", "drop"])
  document.addEventListener(type, (event) => {
    if (!event.dataTransfer?.types.includes("Files")) return;
    event.preventDefault();
    if (type === "dragenter") dragDepth++;
    if (type === "dragleave") dragDepth = Math.max(0, dragDepth - 1);
    if (type === "drop") {
      dragDepth = 0;
      importFiles([...event.dataTransfer.files]).catch((e) => report(e.message));
    }
    $("#drop-overlay").hidden = !dragDepth || !!state.busy;
  });
async function start() {
  icons();
  readConfig();
  render();
  const [capabilities, demo] = await Promise.allSettled([json("status"), json("demo")]);
  if (capabilities.status === "fulfilled") {
    state.engines = capabilities.value.engines || [];
    state.languages = capabilities.value.languages || [];
    if (
      state.languages.length &&
      !state.config.languages.split("+").every((l) => state.languages.includes(l))
    ) {
      state.config.languages = state.languages.includes("ces")
        ? "ces"
        : state.languages.includes("eng")
          ? "eng"
          : state.languages[0];
    }
  }
  if (demo.status === "fulfilled") {
    addDoc(demo.value, "", true);
    if (!current() && !state.busy) setDoc(demo.value.id);
  } else if (!current()) report("Ukázkový dokument se nepodařilo otevřít. " + demo.reason.message);
}
start().catch((e) => report(e.message));
