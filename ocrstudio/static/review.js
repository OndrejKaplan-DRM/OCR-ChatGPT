"use strict";

function needsReview(l) {
  return l.status === "review" || l.status === "single";
}
function risk(l) {
  return l.risk || (l.status === "agree" ? "low" : "medium");
}
function trackEdits() {
  const dirty = [...docMap.values()].some(isDirty);
  projectButtons();
  document.title = (dirty ? "* " : "") + (current() ? current().name + " · " : "") + "OCR Studio";
}
function toolDialog(title, body) {
  const d = $("#dialog");
  $("#dialog-content").innerHTML = `<div class="dialog-head"><h2 id="dialog-title">${esc(title)}</h2>
      <button class="icon" data-action="close-dialog" aria-label="Zavřít">${icon("x")}</button></div>
      <div class="dialog-body">${body}<p id="tool-error" role="alert"></p></div>`;
  d.setAttribute("aria-labelledby", "dialog-title");
  if (!d.open) d.showModal();
}
async function saveChanges(changes, history = null) {
  const doc = current();
  if (!doc || state.busy || (!history && !changes.length)) return;
  if (doc.saving) throw Error("Předchozí oprava se ještě ukládá.");
  doc.saving = true;
  let snapshot;
  try {
    snapshot = await json(
      "edit",
      { id: doc.id },
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ revision: doc.revision, changes, history }),
      },
    );
  } finally {
    doc.saving = false;
  }
  for (const change of changes) {
    const key = draftKey(change);
    if (change.reset || doc.pending.get(key)?.text === change.text) doc.pending.delete(key);
  }
  if (history) doc.traces = {};
  const changed = new Set(changes.map((item) => item.page));
  Object.assign(doc, snapshot);
  doc.edited = doc.results.some((r) => r?.lines.some((l) => l.original));
  if (state.id === doc.id) {
    if (
      changed.has(state.page) &&
      state.filter === "issues" &&
      state.tab === "review" &&
      !needsReview(currentLine() || {})
    ) {
      const currentIndex = result().lines.indexOf(currentLine());
      const unresolved =
        result().lines.find((l, i) => i > currentIndex && needsReview(l)) ||
        result().lines.find(needsReview);
      state.line = unresolved?.id ?? null;
    }
    render();
    $(".review-row.current")?.scrollIntoView({ block: "nearest" });
  }
  trackEdits();
}
function editBar(line) {
  const input = esc(current().pending.get(state.page + "/" + line.id)?.text ?? line.text);
  const proposal = line.suggestion || line.text;
  const original = line.original || line;
  const variants = [
    ...new Set([
      proposal,
      original.text,
      original.alternative,
      ...(original.local_readings || []).map((x) => x.text),
    ]),
  ].filter((text) => text && text !== line.text);
  return `<form id="edit-form" class="edit-bar">
      <label for="line-edit">${needsReview(line) && line.text === proposal ? "Návrh" : "Výstup"}</label>
      <input id="line-edit" class="search" value="${input}" autocomplete="off" maxlength="16000"/>
      <button type="submit" class="button primary small">${icon("check")}Schválit</button>
      ${line.original ? '<button type="button" class="button small" data-action="revert">' + (line.source === "manual" ? "Odstranit doplnění" : "Vrátit OCR") + "</button>" : ""}
    </form>
    ${variants.length ? `<div class="choices">${variants.map((text) => `<button data-proposal="${esc(text)}" title="Převzít do pole pro úpravy">${text === proposal ? "Návrh" : "Alternativa"} · <b>${esc(text)}</b></button>`).join("")}</div>` : ""}`;
}
function focusEdit() {
  const input = $("#line-edit");
  input?.focus();
  input?.select();
}
document.addEventListener("submit", async (event) => {
  if (event.target.id !== "edit-form") return;
  event.preventDefault();
  const line = currentLine();
  if (line) {
    try {
      await saveChanges([{ page: state.page, line: line.id, text: $("#line-edit").value }]);
    } catch (e) {
      report(e.message);
    }
  }
});
function previewMatch(matches, pos, query) {
  const m = matches[pos];
  const panel = $("#matches");
  panel.textContent = query.value ? "Žádné výskyty" : "";
  if (m) {
    const title = document.createElement("b");
    title.textContent = pos + 1 + " / " + matches.length + " · strana " + (m.page + 1);
    const paragraph = document.createElement("p"),
      highlight = document.createElement("mark");
    highlight.textContent = m.text.slice(m.start, m.end);
    paragraph.append(m.text.slice(0, m.start), highlight, m.text.slice(m.end));
    panel.replaceChildren(title, paragraph);
  }
  for (const id of ["find-next", "replace-one", "replace-all"]) $("#" + id).disabled = !m;
  if (m) {
    state.page = m.page;
    state.line = m.line;
    state.region = null;
    state.tab = "compare";
    render();
    revealLine();
  }
}
function findMatches(doc, query) {
  const matches = [];
  if (query.value) {
    const pattern = new RegExp(
      query.value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"),
      $("#match-case").checked ? "gu" : "giu",
    );
    doc.results.forEach((page, i) =>
      page?.lines.forEach((l) => {
        for (const hit of l.text.matchAll(pattern)) {
          matches.push({
            page: i,
            line: l.id,
            text: l.text,
            start: hit.index,
            end: hit.index + hit[0].length,
          });
        }
      }),
    );
  }
  return matches;
}

function findReplace() {
  if (!current() || state.busy || !readyForOutput()) return;
  const doc = current();
  const count = doc.results.filter(Boolean).length;
  toolDialog(
    "Najít a nahradit",
    `<div class="find-form">
    <label>Najít<input type="search" class="search" id="find-text" autocomplete="off"></label>
    <label>Nahradit za<input class="search" id="replace-text" autocomplete="off"></label>
    <label class="inline-actions"><input id="match-case" type="checkbox" checked>Rozlišovat velká a malá písmena</label>
    <p>Všechny zpracované strany · ${count} z ${doc.pages.length}. Změněné řádky zůstanou v seznamu ke kontrole.</p>
    <div id="matches"></div><div class="inline-actions">
    <button id="find-next" class="button small">Další</button>
    <button id="replace-one" class="button small">Nahradit</button>
    <button id="replace-all" class="button small primary">Nahradit vše</button></div></div>`,
  );
  let matches = [],
    pos = 0;
  const query = $("#find-text");
  function locate() {
    pos = 0;
    matches = findMatches(doc, query);
    previewMatch(matches, pos, query);
  }
  async function replace(all) {
    const chosen = all ? matches : matches.slice(pos, pos + 1);
    const batch = new Map(),
      replacement = $("#replace-text").value;
    for (const m of [...chosen].reverse()) {
      const key = m.page + "/" + m.line;
      const text = batch.get(key)?.text ?? m.text;
      batch.set(key, {
        page: m.page,
        line: m.line,
        replace: true,
        text: text.slice(0, m.start) + replacement + text.slice(m.end),
      });
    }
    if (
      all &&
      chosen.length > 1 &&
      !confirm("Nahradit " + chosen.length + " výskytů v " + batch.size + " řádcích?")
    )
      return;
    try {
      await saveChanges([...batch.values()]);
      locate();
      if (all || !matches.length) closeDialog();
    } catch (e) {
      $("#tool-error").textContent = e.message;
    }
  }
  query.oninput = locate;
  $("#match-case").onchange = locate;
  $("#find-next").onclick = () => {
    pos = (pos + 1) % matches.length;
    previewMatch(matches, pos, query);
  };
  $("#replace-one").onclick = () => replace(false);
  $("#replace-all").onclick = () => replace(true);
  locate();
  query.focus();
}
async function saveFile(response, filename, onSaved = null) {
  const url = URL.createObjectURL(await response.blob());
  if (onSaved) pendingDownloads.set(url, onSaved);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => {
    pendingDownloads.delete(url);
    URL.revokeObjectURL(url);
  }, 300000);
}
function tableExports(doc) {
  const tables = [];
  const sheets = new Map();
  doc.results.forEach((page, i) =>
    page?.tables.forEach((table, j) => {
      const name = page.sheet_name;
      if (name && sheets.has(name)) {
        sheets.get(name).rows += table.rows.length;
        return;
      }
      const entry = { table, i, j, name, rows: table.rows.length };
      tables.push(entry);
      if (name) sheets.set(name, entry);
    }),
  );
  if (!tables.length) return "";
  return `<section class="table-exports"><h3>Samostatné tabulky</h3>${tables
    .map(
      ({ table, i, j, name, rows }) =>
        `<button class="table-export" data-sheet="${i}/${j}">${icon("grid")}<span>${name ? "List · " + esc(name) : "Strana " + (i + 1) + " · tabulka " + (j + 1)}
    <small>${rows} × ${table.x_edges.length - 1}${table.inferred ? " · bez linek" : ""} · ${esc(table.rows[0].filter(Boolean).join(" · ").slice(0, 90))}</small></span> XLSX ${icon("download")}</button>`,
    )
    .join("")}</section>`;
}
async function saveTable(page, table) {
  if (!readyForOutput()) return;
  const doc = current();
  const response = await request("export", { id: doc.id, format: "xlsx", page, table });
  await saveFile(response, nameParts(doc.name)[0] + "-s" + (page + 1) + "-t" + (table + 1) + ".xlsx");
}
function recommendedFormat(doc) {
  const pages = doc.results.filter(Boolean);
  const textBlocks = pages.flatMap((p) => p.blocks.filter((b) => b.type === "paragraph"));
  const textLength = textBlocks.reduce((sum, b) => sum + b.text.length, 0);
  const cells = pages.flatMap((p) => p.tables).flatMap((t) => t.rows.flat());
  if (cells.length && (textLength < 140 || textLength < cells.join("").length * 0.6)) return "xlsx";
  return "docx";
}
function menuAt(evt, items) {
  evt.preventDefault();
  const menu = $("#context-menu");
  menu.replaceChildren();
  for (const [label, action] of items) {
    const b = document.createElement("button");
    b.textContent = label;
    b.onclick = () => {
      menu.hidden = true;
      Promise.resolve()
        .then(action)
        .catch((e) => report(e.message));
    };
    menu.append(b);
  }
  menu.hidden = false;
  menu.style.left = Math.max(4, Math.min(evt.clientX, innerWidth - menu.offsetWidth - 5)) + "px";
  menu.style.top = Math.max(4, Math.min(evt.clientY, innerHeight - menu.offsetHeight - 5)) + "px";
  menu.firstChild.focus();
}
document.addEventListener("pointerdown", (e) => {
  if (!e.target.closest("#context-menu")) $("#context-menu").hidden = true;
});
document.addEventListener("click", (e) => {
  const proposal = e.target.closest("[data-proposal]");
  if (proposal) {
    $("#line-edit").value = proposal.dataset.proposal;
    $("#line-edit").dispatchEvent(new Event("input", { bubbles: true }));
    $("#line-edit").focus();
  }
  const sheet = e.target.closest("[data-sheet]");
  if (sheet) saveTable(...sheet.dataset.sheet.split("/").map(Number)).catch((e) => report(e.message));
});
document.addEventListener("dblclick", (e) => {
  const target = e.target.closest("[data-line]");
  if (target) {
    selectLine(target.dataset.line);
    focusEdit();
  } else if (e.target.closest(".compare .paper")) zoom(state.zoom === 100 ? 1 : 0);
});
document.addEventListener("contextmenu", (e) => {
  if (state.busy || $("#dialog").open || !current() || state.tab === "pdf" || state.tab === "scan")
    return;
  const line = e.target.closest("[data-line]");
  if (line) {
    selectLine(line.dataset.line);
    const l = currentLine();
    const items = [
      ["Upravit řádek", focusEdit],
      [
        "Schválit přepis",
        () => saveChanges([{ page: state.page, line: l.id, text: $("#line-edit").value }]),
      ],
      ["Zkopírovat text", () => navigator.clipboard.writeText(l.text)],
      ["Najít a nahradit", findReplace],
    ];
    if (l.original) items.push(["Vrátit původní OCR", actions.revert]);
    const table = result().tables.findIndex((t) =>
      t.cells.some((r) => r.some((c) => c.line_ids.includes(l.id))),
    );
    if (table >= 0) items.push(["Uložit tabulku do Excelu", () => saveTable(state.page, table)]);
    return menuAt(e, items);
  }
  if (e.target.closest(".panel,.document-tools,#doc-name"))
    menuAt(e, [
      ["Rozpoznat stránku", () => recognize()],
      ["Přejít na úpravy PDF", () => setTab("pdf")],
      ["Najít a nahradit", findReplace],
      ["Export dokumentu", () => setTab("export")],
    ]);
});
Object.assign(actions, {
  find: findReplace,
  revert: () => saveChanges([{ page: state.page, line: state.line, reset: true }]),
  "next-risk": () => {
    const refs = current().results.flatMap((r, i) =>
      (r?.lines || []).filter(needsReview).map((l) => ({ i, id: l.id })),
    );
    if (!refs.length) return report("Na zpracovaných stránkách nejsou další sporné řádky.");
    const pos = refs.findIndex((x) => x.i === state.page && x.id === state.line);
    const ref = refs[(pos + 1) % refs.length];
    state.page = ref.i;
    state.line = ref.id;
    state.region = null;
    state.tab = "compare";
    render();
    revealLine();
  },
});
