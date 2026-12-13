"use strict";

function checkedStatus(r) {
  return Number.isFinite(r?.rotation) ? num(r.rotation) + "°" : "–";
}
function placeholder(sym, title, text, action = "", caption = "") {
  const panel = document.createElement("div");
  panel.className = "placeholder";
  const graphic = document.createElement("i");
  graphic.append(iconNode(sym));
  const heading = document.createElement("strong");
  heading.textContent = title;
  panel.append(graphic, heading);
  if (text) {
    const p = document.createElement("p");
    p.textContent = text;
    panel.append(p);
  }
  if (action) {
    const button = document.createElement("button");
    button.className = "button small";
    button.dataset.action = action;
    button.textContent = caption;
    button.disabled = !!state.busy;
    panel.append(button);
  }
  return panel;
}
function metaItem(s, type = "meta-part") {
  const span = document.createElement("span");
  span.className = type;
  span.textContent = s;
  return span;
}
function renderHeader() {
  const doc = current(),
    page = currentPage(),
    r = result(),
    [name, ext] = nameParts(doc?.name);
  $("#doc-name").textContent = doc ? name : "Pracovní plocha";
  $("#crumb-file").textContent = doc ? doc.name : "Pracovní plocha";
  const meta = [];
  if (doc?.sample) meta.push(metaItem("Ukázkový dokument", "pill"));
  if (ext) meta.push(metaItem(ext));
  if (page) meta.push(metaItem(num(page.width) + " × " + num(page.height) + " px"));
  if (doc) meta.push(metaItem("Strana " + (state.page + 1) + " z " + doc.pages.length));
  $("#doc-meta").replaceChildren(...meta);
  const count = (doc?.results || []).reduce(
    (total, page) => total + (page?.lines.filter(needsReview).length || 0),
    0,
  );
  trackEdits();
  $(".review-tools").hidden = !doc || !["compare", "review", "tables"].includes(state.tab);
  $("[data-action=next-risk]").disabled = !count || !!state.busy;
  $$("[data-tab], [data-action=files], [data-action=find]").forEach((b) => (b.disabled = !!state.busy));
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
  button.hidden = state.tab === "pdf";
  button.innerHTML =
    (state.busy ? '<i class="spin">' + icon("load") + "</i>" : icon("scan")) +
    esc(state.busy || "Rozpoznat");
  $$("[data-action=open]").forEach((b) => {
    b.disabled = !!state.busy;
  });
  $("#surface").setAttribute("aria-label", titles[state.tab][1]);
  $("#view-title").textContent = titles[state.tab][1];
  $("#view-icon").replaceChildren(iconNode(titles[state.tab][0]));
  $("#page-status").textContent = doc ? state.page + 1 + " / " + doc.pages.length : "– / –";
  $("[data-action=prev-page]").disabled = !doc || state.page === 0;
  $("[data-action=next-page]").disabled = !doc || state.page + 1 >= doc.pages.length;
  $(".document-tools").hidden = ["pdf", "export"].includes(state.tab);
  if (state.busy)
    $$("[data-action=next-page],[data-action=prev-page]").forEach((b) => (b.disabled = true));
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
    agreed = lines.filter((l) => !needsReview(l)).length;
  return (
    '<div class="summary">' +
    stat("Řádky na stránce", r ? num(lines.length) : "–", "", "lines") +
    stat("Bez upozornění", r ? num(agreed) : "–", "green", "check") +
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
  const svg = svgTag("svg", {
    class: "page-svg",
    viewBox: "0 0 " + w + " " + h,
    "aria-hidden": "true",
  });
  const tableGroup = svgTag("g", {
    stroke: "#75847c",
    "stroke-width": Math.max(0.6, w / 1200),
    fill: "none",
  });
  for (const table of r.tables || []) {
    const box = normalizedBox(table.layout_box || table.box, w, h);
    if (!box) continue;
    const [x, y, bw, bh] = box;
    if (table.merges?.length) {
      const covered = new Set();
      for (const [top, left, bottom, right] of table.merges) {
        for (let r = top; r <= bottom; r++)
          for (let c = left; c <= right; c++) if (r !== top || c !== left) covered.add(r + "/" + c);
      }
      table.cells.forEach((row, r) =>
        row.forEach((cell, c) => {
          if (covered.has(r + "/" + c)) return;
          const [left, top, right, bottom] = cell.box;
          tableGroup.append(
            svgTag("rect", { x: left, y: top, width: right - left, height: bottom - top }),
          );
        }),
      );
      continue;
    }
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
    const words =
      Array.isArray(line.words) && line.words.length && line.text === (line.original?.text ?? line.text)
        ? line.words
        : [line];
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
    b.dataset.risk = risk(line);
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
    view.replaceChildren(
      placeholder(
        "folderOpen",
        state.busy || "Otevřete první dokument",
        "Vyberte soubor nebo jej přetáhněte na pracovní plochu.",
        "open",
        "Vybrat soubor",
      ),
    );
    return;
  }
  const ext = nameParts(current().name)[1];
  const tag = r
    ? '<span class="risk-key"><span class="low">Shoda či schválení</span><span class="medium">Ověřit</span><span class="high">Vyšší riziko</span></span>'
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
    head("document", r?.engines.includes("Office") ? "Text ze souboru" : "Výsledek OCR", tag) +
    '<div class="scroller"></div></section></div>' +
    summary(r);
  const left = $(".source .scroller"),
    right = $(".output .scroller");
  paperFor(left, page, r, true);
  if (r) paperFor(right, page, r, false);
  else
    right.replaceChildren(
      placeholder(
        "scan",
        state.busy || "Stránka čeká na rozpoznání",
        "Spusťte OCR pro porovnání řádků se zdrojem.",
        state.busy ? "" : "recognize",
        "Rozpoznat stránku",
      ),
    );
  if (r) {
    synchronizeScroll(left, right, r, page);
    bindAreaSelection(left, page);
  }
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
  return state.filter === "issues" ? lines.filter(needsReview) : lines;
}
function reviewPageIndex() {
  const pages = current()?.results || [];
  const index = document.createDocumentFragment();
  if (pages.length < 2) return index;
  const strip = document.createElement("div");
  strip.className = "page-index";
  strip.setAttribute("aria-label", "Kontrola podle stránek");
  pages.forEach((page, i) => {
    const count = page?.lines.filter(needsReview).length;
    const b = document.createElement("button");
    b.dataset.reviewPage = i;
    b.setAttribute("aria-pressed", String(i === state.page));
    if (count) b.className = "flagged";
    b.textContent =
      "Str. " +
      (i + 1) +
      " · " +
      (page ? (count ? count + " ke kontrole" : "bez upozornění") : "nezpracováno");
    strip.append(b);
  });
  index.append(strip);
  return index;
}
function renderReview() {
  const r = result(),
    view = $("#view");
  const index = reviewPageIndex();
  if (!r) {
    view.replaceChildren(
      index,
      placeholder(
        "scan",
        "Chybí výsledek rozpoznání",
        "Pro kontrolu čtení otevřete a rozpoznejte stránku.",
        current() ? "recognize" : "open",
        current() ? "Rozpoznat stránku" : "Otevřít dokument",
      ),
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
    '" data-risk="' +
    risk(l) +
    '" data-line="' +
    esc(l.id) +
    '"><span class="line-index">' +
    String(i + 1).padStart(2, "0") +
    '</span><span class="line-preview">' +
    esc(l.text || l.alternative || "Prázdný řádek") +
    (l.suggestion && l.text !== l.suggestion
      ? '<small class="proposed">Návrh · ' + esc(l.suggestion) + "</small>"
      : "") +
    '</span><span class="row-count">' +
    esc(l.char_count) +
    ' zn.</span><span class="status-label ' +
    (labels[l.status] ? l.status : "review") +
    '">' +
    esc(statusText(l.status)) +
    "</span></button>";
  const list = lines.length
    ? '<div class="review-list">' +
      r.lines.map((l, i) => (state.filter === "issues" && !needsReview(l) ? "" : row(l, i))).join("") +
      "</div>"
    : "";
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
  view.prepend(index);
  const selected = $(".page-index [aria-pressed=true]");
  if (selected)
    selected.parentNode.scrollLeft = selected.offsetLeft - selected.parentNode.offsetLeft - 30;
  if (!lines.length)
    $(".review-wrap").append(
      placeholder(
        "check",
        r.lines?.length ? "Žádné označené řádky" : "Žádný rozpoznaný řádek",
        r.lines?.length
          ? "Na této straně nezbývá žádný označený řádek."
          : "Zkontrolujte prázdné nebo obtížně čitelné části předlohy.",
      ),
    );
  $("#line-filter").value = state.filter;
}
function renderExport() {
  const doc = current(),
    view = $("#view");
  if (!doc) {
    view.replaceChildren(placeholder("folderOpen", "Chybí dokument", "", "open", "Otevřít dokument"));
    return;
  }
  const count = doc.pages.filter((_, i) => doc.results[i]).length;
  const complete = count === doc.pages.length;
  const suggested = recommendedFormat(doc);
  const opts = Object.entries(formats)
    .map(
      ([ext, [name, description]]) =>
        '<label class="format"><input type="radio" name="format" value="' +
        ext +
        '"' +
        (state.format === ext ? " checked" : "") +
        "><span><b>" +
        name +
        (suggested === ext ? " · doporučeno" : "") +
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
    "</button></div>" +
    tableExports(doc) +
    '<p class="pdf-link"><button class="button small" data-tab="pdf">' +
    icon("pages") +
    "Sestavit a uložit PDF</button></p></div>";
}
