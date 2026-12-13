"use strict";

const paths = {
  save: '<path d="M5 3h12l4 4v13a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a2 2 0 0 1 2-2Z"/><path d="M7 3v6h9V3M7 21v-8h10v8"/>',
  redo: '<path d="M15 4l5 5-5 5M20 9H9a6 6 0 0 0 0 12h6"/>',
  search: '<circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6"/>',
  pages:
    '<rect x="7" y="3" width="13" height="16" rx="1.5"/><path d="M4 6v14a2 2 0 0 0 2 2h11M10 8h7M10 12h4"/>',
  pulse: '<path d="M2 12h5l3-9 4 18 3-9h5"/>',
  grid: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14h18M10 4v16"/>',
  trash: '<path d="M4 7h16M9 4h6M6 7l1 14h10l1-14M10 11v6M14 11v6"/>',
  pen: '<path d="m4 16 11-13 6 5-11 13-6-5ZM7 13l6 5M3 20l2-3 3 2-1 2H3Z"/>',
  note: '<path d="M4 3h16v13l-6 5H4zM14 21v-6h6M8 8h8M8 12h4"/>',
  undo: '<path d="m9 4-6 6 6 6M3 10h11a6 6 0 0 1 6 6v3"/>',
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
const symbolCache = new Map();
function iconNode(name) {
  if (!symbolCache.has(name)) {
    const template = document.createElement("template");
    template.innerHTML = icon(name);
    symbolCache.set(name, template.content.firstElementChild);
  }
  return symbolCache.get(name).cloneNode(true);
}
function icons(root = document) {
  $$("i[data-icon]", root).forEach((i) => {
    i.replaceChildren(iconNode(i.dataset.icon));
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
const labels = {
  approved: "Schváleno",
  native: "Původní text",
  agree: "Shoda",
  review: "Ke kontrole",
  single: "Jedno čtení",
};
const titles = {
  tables: ["grid", "Kontrola tabulek"],
  scan: ["pulse", "Průběh rozpoznání"],
  pdf: ["pages", "Sestavení a poznámky"],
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
      typeof message === "string" && message
        ? message
        : "Požadavek selhal (HTTP " + response.status + ").",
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
  alert.replaceChildren();
  if (!message) return;
  const graphic = document.createElement("i");
  graphic.append(iconNode("alert"));
  const text = document.createElement("span");
  text.className = "message";
  text.textContent = message;
  const close = document.createElement("button");
  close.className = "icon";
  close.dataset.action = "dismiss";
  close.setAttribute("aria-label", "Zavřít upozornění");
  close.append(iconNode("x"));
  alert.append(graphic, text, close);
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
  data.pending = new Map();
  data.savedRev = data.revision;
  data.savedPDF = "";
  if (!Array.isArray(data.results)) data.results = data.pages.map(() => null);
  docMap.set(data.id, data);
}
function setDoc(id) {
  if (!docMap.has(id)) return;
  state.id = id;
  state.page = current().restored?.page ?? 0;
  delete current().restored;
  state.line = null;
  state.region = null;
  state.zoom = 100;
  state.tab = "compare";
  report();
  render();
}
function setTab(tab) {
  if (!titles[tab]) return;
  if (state.busy && tab !== state.tab) return;
  if (tab === "export" && current()) state.format = recommendedFormat(current());
  if (tab === "pdf" && current()?.pdf && !current().pdf.changed) current().pdf.index = state.page;
  state.tab = tab;
  render();
}
function setBusy(label) {
  state.busy = label;
  render();
}
function render() {
  stopPlayback();
  renderHeader();
  $("#view").inert = !!state.busy && state.tab !== "scan";
  if (state.tab === "scan") renderScan();
  if (state.tab === "tables") renderTables();
  if (state.tab === "pdf") renderPdf();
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
      b.tabIndex =
        active || (!state.line && b.dataset.line === String(result()?.lines?.[0]?.id)) ? 0 : -1;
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
  if (state.busy) return;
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
async function download() {
  const doc = current();
  if (!doc || state.busy || !readyForOutput()) return;
  const ext = state.format;
  setBusy("Exportuji");
  try {
    const response = await request("export", { id: doc.id, format: ext });
    await saveFile(response, nameParts(doc.name)[0] + "." + ext);
    announce("Soubor je připravený k uložení.");
  } finally {
    setBusy("");
  }
}
const supported = /\.(pdf|jpe?g|png|tiff?|bmp|webp|docx|xlsx|ocrstudio)$/i;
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
      '<ul class="help-list"><li>Otevřete obrázek, PDF, DOCX nebo XLSX. Více souborů můžete přetáhnout na pracovní plochu.</li><li>Po rozpoznání vyberte řádek. Oba panely označí stejné místo a pod dokumentem uvidíte čtení a počet znaků.</li><li>V Kontrole najdete také řádky s jediným čtením. Shoda dvou metod sama o sobě nezaručuje správnost.</li><li>Dvojklikem upravíte řádek. Pravé tlačítko zobrazí akce podle místa a Ctrl+H hledá v dokumentu.</li><li>Na kartě Tabulky můžete doplnit prázdné buňky. Tlačítko Znovu přečíst prověří výřez. Návrh můžete před schválením změnit.</li><li>Na kartě Úpravy PDF přesuňte miniatury, přidejte dokumenty a poznámky. Dvojklik na stránku vloží komentář.</li><li>Alt+1 až Alt+6 přepíná porovnání, kontrolu, export, PDF, průběh OCR a tabulky. Ctrl+S uloží projekt včetně rozpracovaných oprav. Ctrl+Z a Ctrl+Y vracejí a obnovují změny přepisu. Šipky nahoru a dolů procházejí vybrané řádky.</li></ul>';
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
  recognize: () => recognize(false),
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
  if (b.dataset.reviewPage != null) {
    changePage(Number(b.dataset.reviewPage) - state.page);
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
function gridKey(event) {
  const cell = event.target.closest("[data-grid]");
  if (event.key === "F2" || event.key === "Enter") {
    event.preventDefault();
    $("#cell-edit")?.focus();
    return;
  }
  const [r, c] = cell.dataset.grid.split("/").map(Number);
  const td = cell.parentElement;
  const ref = {
    ArrowLeft: [r, c - 1],
    ArrowRight: [r, c + td.colSpan],
    ArrowDown: [r + td.rowSpan, c],
    ArrowUp: [r - 1, c],
  }[event.key];
  if (!ref) return;
  event.preventDefault();
  const table = result().tables[state.table];
  const anchor = mergeMap(table).get(cellKey(...ref)) || ref;
  const next = $('[data-grid="' + cellKey(...anchor) + '"]');
  if (next) {
    next.focus();
    next.click();
  }
}
document.addEventListener("keydown", (event) => {
  if (!$("#dialog").open && (event.ctrlKey || event.metaKey) && !event.altKey) {
    const key = event.key.toLowerCase();
    const editing = event.target.closest("input,textarea,select");
    if (key === "s" || (!editing && ["z", "y"].includes(key))) {
      event.preventDefault();
      if (state.busy || !current()) return;
      const action = key === "s" ? "save-project" : key === "y" || event.shiftKey ? "redo" : "undo";
      if (state.tab === "pdf" && action !== "save-project") {
        if (action === "undo") actions["pdf-undo"]();
      } else
        Promise.resolve()
          .then(actions[action])
          .catch((e) => report(e.message));
      return;
    }
  }
  if (event.key === "Escape" && !$("#context-menu").hidden) {
    $("#context-menu").hidden = true;
    return;
  }
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "h" && !$("#dialog").open) {
    event.preventDefault();
    findReplace();
    return;
  }
  if ($("#dialog").open || event.target.closest("input,textarea,select") || state.busy) return;
  if (event.altKey && ["1", "2", "3", "4", "5", "6"].includes(event.key)) {
    event.preventDefault();
    setTab(["compare", "review", "export", "pdf", "scan", "tables"][Number(event.key) - 1]);
    return;
  }
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "o") {
    event.preventDefault();
    if (!state.busy) actions.open();
    return;
  }
  if (event.target.closest("[data-grid]")) return gridKey(event);
  if (event.key === "Escape") {
    if ($("#new-line[aria-pressed=true]")) $("#new-line").click();
    else selectLine(null);
  }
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
document.addEventListener("DOMContentLoaded", () => start().catch((e) => report(e.message)));
