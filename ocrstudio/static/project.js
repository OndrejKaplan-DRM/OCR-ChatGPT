"use strict";

// Only the desktop shell can confirm that a file dialog ended in a successful write.
const pendingDownloads = new Map();
window.downloadComplete = (url) => {
  const saved = pendingDownloads.get(url);
  pendingDownloads.delete(url);
  saved?.();
};

function pdfStamp(doc) {
  return doc.pdf?.changed ? JSON.stringify(doc.pdf.pages) : "";
}
function isDirty(doc) {
  return (
    doc.pending.size > 0 ||
    doc.saving ||
    doc.revision !== doc.savedRev ||
    pdfStamp(doc) !== doc.savedPDF
  );
}
function projectButtons() {
  const doc = current();
  const waiting = !!doc?.pending?.size;
  $("#pending").hidden = !waiting;
  if (waiting) $("#pending-status").textContent = "Rozepsané řádky · " + doc.pending.size;
  $("#pending").inert = !!state.busy;
  $("[data-action=save-project]").disabled = !doc || !!state.busy;
  for (const action of ["undo", "redo"]) {
    const b = $("[data-action=" + action + "]");
    b.disabled = !!state.busy || !doc?.["can_" + action] || waiting;
  }
}
function readyForOutput() {
  if (current()?.saving) {
    report("Počkejte na dokončení opravy.");
    return false;
  }
  if (current()?.pending.size) {
    report("Máte rozepsané úpravy. Schvalte je nebo je zařaďte ke kontrole.");
    return false;
  }
  return true;
}
function restoreProject(doc) {
  for (const other of doc.related || []) addDoc(other);
  delete doc.related;
  const draft = doc.restored?.draft;
  if (draft) {
    doc.pdf = { ...draft, tool: "move", zoom: 1, undo: [], changed: true };
    doc.savedPDF = pdfStamp(doc);
  }
  doc.project = true;
}

async function applyPending() {
  const edits = [...current().pending.values()];
  if (edits.length) await saveChanges(edits);
  report();
}
function saveProject() {
  const doc = current();
  if (!doc || state.busy || doc.saving) return;
  const pdf = doc.pdf?.changed;
  toolDialog(
    "Uložit rozpracovaný projekt",
    `<div class="project-summary">
    <strong>${esc(doc.name)}</strong>
    <p>${doc.results.filter(Boolean).length} z ${doc.pages.length} stran zpracováno${pdf ? " · sestava PDF s " + doc.pdf.pages.length + " stranami" : ""}</p>
    <p>Soubor <b>.ocrstudio</b> otevřete znovu tlačítkem Otevřít. Obsahuje předlohu se všemi původními stranami, přepisy, schválení a rozpracovanou sestavu PDF včetně poznámek. U Office se ukládá náhled s textem.</p>
    <p>Projekt je nešifrovaný. Uložte jej do soukromé složky. Historie změn a přehrávání OCR zůstávají v této relaci.</p>
    ${doc.pending.size ? "<p><b>Rozepsané řádky budou zařazeny ke kontrole.</b></p>" : ""}
    <button class="button primary" id="commit-project">${icon("save")}Uložit projekt</button></div>`,
  );
  $("#commit-project").onclick = async () => {
    $("#commit-project").disabled = true;
    try {
      await applyPending();
      if (current() !== doc || !$("#commit-project")?.isConnected || !$("#dialog").open) return;
      const stamp = pdfStamp(doc),
        revision = doc.revision;
      const body = { revision, page: state.page };
      if (pdf) body.draft = { pages: doc.pdf.pages, index: doc.pdf.index };
      const response = await request(
        "project",
        { id: doc.id },
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
      );
      if (!$("#commit-project")?.isConnected || !$("#dialog").open) return;
      closeDialog();
      await saveFile(response, nameParts(doc.name)[0] + ".ocrstudio", () => {
        doc.savedPDF = stamp;
        doc.savedRev = revision;
        doc.project = true;
        trackEdits();
        if (doc === current()) announce("Projekt byl uložen.");
      });
    } catch (error) {
      if ($("#tool-error")) $("#tool-error").textContent = error.message;
      else report(error.message);
    } finally {
      if ($("#commit-project")) $("#commit-project").disabled = false;
    }
  };
}
async function historyChange(direction) {
  const doc = current();
  if (!doc || !doc["can_" + direction] || !readyForOutput()) return;
  await saveChanges([], direction);
  if (current() !== doc) return;
  if (!currentLine()) state.line = null;
  render();
  if (state.line) revealLine();
  announce(direction === "undo" ? "Vráceno" : "Obnoveno");
}
function draftKey(change) {
  return (
    change.page +
    "/" +
    (change.line ?? (change.area ? "area-" + change.area.join("-") : "new-" + change.cell.join("-")))
  );
}
function recordPending(change, original) {
  const key = draftKey(change);
  if (change.text === original) current().pending.delete(key);
  else current().pending.set(key, { ...change, replace: true });
  trackEdits();
}
document.addEventListener("input", (e) => {
  if (e.target.id !== "line-edit" || !currentLine()) return;
  const text = e.target.value,
    line = state.line,
    page = state.page;
  recordPending({ page, line, text }, currentLine().text);
});
Object.assign(actions, {
  "save-project": saveProject,
  undo: () => historyChange("undo"),
  redo: () => historyChange("redo"),
  "pending-apply": applyPending,
  "pending-drop": () => {
    if (!confirm("Opravdu zahodit všechny rozepsané řádky tohoto dokumentu?")) return;
    current().pending.clear();
    report();
    render();
  },
  "pending-show": () => {
    const first = current().pending.values().next().value;
    if (!first) return;
    state.page = first.page;
    state.line = first.line ?? null;
    state.region = null;
    if (first.cell) {
      [state.table, state.cellRow, state.cellCol] = first.cell;
      setTab("tables");
      $("#cell-edit")?.focus();
      return;
    }
    setTab("compare");
    revealLine();
    focusEdit();
  },
});
