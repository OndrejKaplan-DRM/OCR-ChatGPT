"use strict";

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
  if (!l || !["review", "compare"].includes(state.tab)) {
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
      l.fragments
        ? "Tesseract po narovnání"
        : r.engines?.[l.source === "secondary" ? 1 : 0] || "Výstup OCR",
      (l.original || l).char_count,
      (l.original || l).text,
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
    editBar(l) +
    (l.fragments
      ? '<p class="reasons">Původní části · ' +
        l.fragments.map((part) => esc(part.text)).join(" / ") +
        "</p>"
      : "") +
    (l.reasons?.length ? '<p class="reasons">' + esc(l.reasons.join(" · ")) + "</p>" : "") +
    "</section>";
  drawCrop();
  attachReread($("#edit-form"), $("#line-edit"), { line: l.id });
}
