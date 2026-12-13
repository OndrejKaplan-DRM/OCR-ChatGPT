"use strict";

function gridNode(tag, cls, text) {
  const node = document.createElement(tag);
  node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}
function gridButton(text, callback, symbol) {
  const button = gridNode("button", "button small", text);
  button.type = "button";
  if (symbol) button.prepend(iconNode(symbol));
  button.onclick = () =>
    Promise.resolve()
      .then(callback)
      .catch((e) => report(e.message));
  return button;
}
function readingChoice(input, text, methods) {
  const button = gridNode("button", "reread-variant");
  button.type = "button";
  button.append(gridNode("b", "", text), gridNode("small", "", methods.join(" · ")));
  button.title = "Převzít do rozepsaného přepisu";
  button.onclick = () => {
    input.value = text;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.focus();
  };
  return button;
}
function attachReread(form, input, target) {
  const details = gridNode("div", "reread-list");
  details.setAttribute("aria-live", "polite");
  form.after(details);
  const retry = gridButton(
    "Znovu přečíst",
    async () => {
      retry.disabled = true;
      const spin = gridNode("i", "spin");
      spin.append(iconNode("load"));
      details.replaceChildren(
        spin,
        "Čtu výřez · Tesseract" + (state.config.second ? " a RapidOCR" : ""),
      );
      try {
        const answer = await json(
          "recheck",
          { id: current().id, page: state.page },
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ revision: current().revision, ...target, ...state.config }),
          },
        );
        if (!input.isConnected) return;
        details.replaceChildren(
          gridNode(
            "p",
            "",
            answer.variants.length
              ? "Kliknutím převezmete návrh do pole. Změnu potvrdíte tlačítkem Schválit."
              : "Výřez se nepodařilo přečíst.",
          ),
        );
        for (const row of answer.variants) details.append(readingChoice(input, row.text, row.methods));
        for (const warning of answer.warnings) details.append(gridNode("p", "", warning));
      } catch (error) {
        details.textContent = error.message;
      } finally {
        retry.disabled = false;
      }
    },
    "scan",
  );
  retry.dataset.recheck = "";
  form.append(retry);
}
function columnLabel(c) {
  let label = "";
  for (let n = c + 1; n; n = Math.floor((n - 1) / 26))
    label = String.fromCharCode(65 + ((n - 1) % 26)) + label;
  return label;
}
function cellKey(r, c) {
  return r + "/" + c;
}
function mergeMap(table) {
  const spans = new Map();
  for (const span of table.merges || []) {
    const [top, left, bottom, right] = span;
    for (let i = top; i <= bottom; i++)
      for (let j = left; j <= right; j++) spans.set(cellKey(i, j), span);
  }
  return spans;
}
async function cellCrop(canvas, cell) {
  const page = currentPage(),
    img = sourceImage(page);
  const bounds = normalizedBox(cell.box, page.width, page.height);
  if (!bounds) return;
  try {
    await img.decode();
    if (!canvas.isConnected) return;
    const [x, y, w, h] = bounds;
    canvas.width = w;
    canvas.height = h;
    canvas.getContext("2d").drawImage(img, x, y, w, h, 0, 0, w, h);
    canvas.dataset.ready = "true";
  } catch {
    if (canvas.isConnected) canvas.replaceWith("Náhled není k dispozici.");
  }
}
function editGridLine(panel, lines, address, selected) {
  const line = lines.find((l) => l.id === selected) || lines[0];
  state.line = line?.id ?? null;
  const change = { page: state.page, ...(line ? { line: line.id } : { cell: address }) };
  const form = gridNode("form", "cell-form"),
    input = gridNode("input", "search");
  input.id = "cell-edit";
  input.maxLength = 16000;
  input.autocomplete = "off";
  const label = gridNode("label", "", line ? "Přepis" : "Doplnit prázdnou buňku");
  label.htmlFor = input.id;
  const original = line?.text ?? "";
  input.value = current().pending.get(draftKey(change))?.text ?? original;
  const submit = gridNode("button", "button small primary", "Schválit");
  submit.prepend(iconNode("check"));
  submit.disabled = !line && !input.value.trim();
  input.oninput = () => {
    submit.disabled = !line && !input.value.trim();
    recordPending({ ...change, text: input.value }, original);
  };
  form.append(label, input, submit);
  form.onsubmit = async (e) => {
    e.preventDefault();
    try {
      await saveChanges([{ ...change, text: input.value }]);
      $(".sheet-grid .current")?.focus();
    } catch (error) {
      report(error.message);
    }
  };
  panel.append(form);
  attachReread(form, input, lines.length > 1 ? { line: line.id } : { cell: address });
  if (line?.suggestion && line.suggestion !== original)
    panel.append(readingChoice(input, line.suggestion, ["Návrh ke kontrole"]));
  if (line?.reasons?.length) panel.append(gridNode("p", "cell-hint", line.reasons.join(" · ")));
  if (line?.original)
    panel.append(
      gridButton(
        line.empty_cell ? "Vrátit prázdnou buňku" : "Vrátit původní čtení",
        () => saveChanges([{ ...change, reset: true }]),
        "undo",
      ),
    );
  if (line) panel.append(gridButton("Najít na stránce", actions["show-on-page"], "compare"));
}
function cellDetail(panel, cell, lines, r, c, selected) {
  const offset = result().sheet_offset || 0;
  const label = columnLabel(c) + (r + 1 + offset);
  const title = gridNode("h3", "", "Buňka " + label);
  const l = lines.find(needsReview) || lines[0];
  title.append(
    gridNode("span", "status-label " + (l?.status || "blank"), l ? statusText(l.status) : "Bez textu"),
  );
  const canvas = gridNode("canvas", "cell-crop");
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "Předloha buňky " + label);
  const frame = gridNode("div", "crop-frame");
  frame.append(canvas);
  panel.replaceChildren(
    title,
    gridNode("small", "", cell.native ? "Předloha · náhled Office" : "Výřez předlohy"),
    frame,
  );
  cellCrop(canvas, cell);
  if (lines.length > 1) {
    const select = gridNode("select", "select");
    select.setAttribute("aria-label", "Řádek v buňce");
    lines.forEach((l, i) =>
      select.add(new Option(i + 1 + ". " + l.text, l.id, false, l.id === selected)),
    );
    select.onchange = () => cellDetail(panel, cell, lines, r, c, select.value);
    panel.append(select);
  }
  editGridLine(panel, lines, [state.table, r, c], selected);
}
function gridEntry(cell, r, c, lines, span, panel) {
  const address = columnLabel(c) + (r + 1 + (result().sheet_offset || 0));
  const td = gridNode("td", "");
  if (span) {
    td.rowSpan = span[2] - r + 1;
    td.colSpan = span[3] - c + 1;
  }
  const attention = lines.some(needsReview);
  const level = attention
    ? lines.some((l) => risk(l) === "high")
      ? "high"
      : "medium"
    : lines.length
      ? "low"
      : "blank";
  const b = gridNode("button", "sheet-entry " + level, cell.text || "—");
  b.dataset.grid = cellKey(r, c);
  b.tabIndex = -1;
  b.setAttribute(
    "aria-label",
    address + " · " + (cell.text || "bez textu") + (attention ? " · ověřit" : ""),
  );
  b.title = address + " · " + (cell.text || "Prázdná buňka");
  if (attention || !lines.length) b.dataset.inspect = "";
  b.onclick = () => {
    const old = $(".sheet-grid .current");
    if (old) {
      old.classList.remove("current");
      old.tabIndex = -1;
    }
    b.tabIndex = 0;
    b.classList.add("current");
    state.cellRow = r;
    state.cellCol = c;
    cellDetail(panel, cell, lines, r, c, state.line);
  };
  b.ondblclick = () => {
    $("#cell-edit").focus();
    $("#cell-edit").select();
  };
  b.oncontextmenu = (e) => {
    b.click();
    menuAt(e, [
      ["Upravit buňku", () => $("#cell-edit").focus()],
      ["Znovu přečíst", () => panel.querySelector("[data-recheck]").click()],
      ["Zkopírovat obsah", () => navigator.clipboard.writeText(cell.text)],
      ["Uložit tabulku do Excelu", () => saveTable(state.page, state.table)],
    ]);
  };
  td.append(b);
  return td;
}
function buildSheet(table, panel) {
  const grid = gridNode("table", "sheet-grid"),
    header = grid.createTHead().insertRow();
  grid.setAttribute("aria-label", "Rozpoznané buňky");
  header.append(gridNode("th", "", ""));
  table.cells[0].forEach((_, c) => header.append(gridNode("th", "", columnLabel(c))));
  const lines = new Map(result().lines.map((l) => [l.id, l]));
  const spans = mergeMap(table),
    body = grid.createTBody();
  table.cells.forEach((cells, r) => {
    const row = body.insertRow();
    row.append(gridNode("th", "", r + 1 + (result().sheet_offset || 0)));
    cells.forEach((cell, c) => {
      const span = spans.get(cellKey(r, c));
      if (span && (span[0] !== r || span[1] !== c)) return;
      row.append(
        gridEntry(
          cell,
          r,
          c,
          cell.line_ids.map((id) => lines.get(id)),
          span,
          panel,
        ),
      );
    });
  });
  return grid;
}
function tablePicker(available, selected) {
  const select = gridNode("select", "select");
  select.setAttribute("aria-label", "Tabulky v dokumentu");
  if (!selected) select.add(new Option("Přejít k tabulce…", ""));
  for (const { table, page, i } of available) {
    const title = current().results[page].sheet_name || "Tabulka " + (i + 1);
    select.add(
      new Option(
        "Strana " +
          (page + 1) +
          " · " +
          title +
          " · " +
          table.cells.length +
          " × " +
          table.cells[0].length +
          (table.inferred ? " · odhad bez linek" : ""),
        page + "/" + i,
        false,
        table === selected,
      ),
    );
  }
  select.onchange = () => {
    if (!select.value) return;
    [state.page, state.table] = select.value.split("/").map(Number);
    state.cellRow = state.cellCol = 0;
    state.line = state.region = null;
    render();
  };
  return select;
}
function renderTables() {
  const view = $("#view"),
    doc = current(),
    page = result();
  const available =
    doc?.results.flatMap((p, page) => (p?.tables || []).map((table, i) => ({ table, page, i }))) || [];
  const bar = gridNode("div", "sheet-bar");
  if (!page?.tables[state.table]) state.table = 0;
  const table = page?.tables[state.table];
  if (available.length) bar.append(tablePicker(available, table));
  view.replaceChildren(bar);
  if (!table) {
    const title = !doc
      ? "Otevřete první dokument"
      : !page
        ? "Strana čeká na rozpoznání"
        : "Na straně jsem nenašla tabulku";
    const text = available.length
      ? "V nabídce jsou tabulky z dalších stran."
      : "Zkontrolujte rozložení v porovnání.";
    view.append(
      placeholder(
        "grid",
        title,
        doc ? text : "",
        !doc ? "open" : page ? "to-compare" : "recognize",
        !doc ? "Otevřít" : page ? "Porovnání" : "Rozpoznat",
      ),
    );
    return;
  }
  const area = gridNode("div", "sheet-area"),
    scroll = gridNode("div", "sheet-scroll");
  const panel = gridNode("aside", "cell-panel");
  const grid = buildSheet(table, panel);
  scroll.append(grid);
  area.append(scroll, panel);
  const review = $$("[data-inspect]", grid);
  const next = gridButton(
    "Ověřit a doplnit · " + review.length,
    () => {
      const b = review[(review.indexOf($(".current", grid)) + 1) % review.length];
      b.click();
      b.focus();
    },
    "alert",
  );
  next.disabled = !review.length;
  const save = gridButton(
    page.sheet_name ? "Uložit celý list do XLSX" : "Uložit tabulku do XLSX",
    () => saveTable(state.page, state.table),
    "download",
  );
  save.id = "save-sheet";
  bar.append(next, save);
  view.append(
    area,
    gridNode(
      "p",
      "sheet-hint",
      "Šipky přesouvají výběr. Dvojklik nebo F2 otevře přepis. Pomlčka v prázdné buňce se neexportuje.",
    ),
  );
  const active =
    $('[data-grid="' + cellKey(state.cellRow, state.cellCol) + '"]', grid) ||
    review[0] ||
    $("[data-grid]", grid);
  active.click();
  active.scrollIntoView({ block: "nearest", inline: "nearest" });
}
actions["to-compare"] = () => setTab("compare");
