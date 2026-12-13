"use strict";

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
        const project = /\.ocrstudio$/i.test(file.name);
        const data = await json(
          project ? "project/open" : "import",
          { filename: file.name },
          { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file },
        );
        addDoc(data, file.webkitRelativePath || "");
        if (project) restoreProject(data);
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
            '<details class="folder-group" open><summary>' +
            esc(k) +
            "</summary>" +
            draw(v) +
            "</details>",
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
  if (
    [...docMap.values()].some(
      (d) =>
        d !== doc &&
        d.pdf?.changed &&
        [...d.pdf.pages, ...d.pdf.undo.flatMap((u) => u.pages)].some((p) => p.id === id),
    )
  ) {
    throw Error(
      "Dokument je použitý v rozpracované sestavě PDF. Nejprve dokončete nebo zavřete sestavu.",
    );
  }
  if (isDirty(doc) && !confirm("Zavřít dokument a zahodit jeho pracovní úpravy?")) return;
  await json("forget", { id }, { method: "POST" });
  docMap.delete(id);
  trackEdits();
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
