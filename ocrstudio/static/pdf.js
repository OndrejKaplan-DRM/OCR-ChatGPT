"use strict";

function draftPages(doc) {
  return doc.pages.map((_, index) => ({ id: doc.id, index, rotation: 0, marks: [] }));
}
function draft() {
  const doc = current();
  if (!doc) return null;
  if (!doc.pdf)
    doc.pdf = {
      pages: draftPages(doc),
      index: state.page,
      tool: "move",
      undo: [],
      changed: false,
      zoom: 1,
    };
  return doc.pdf;
}
function pdfChange(change) {
  const d = draft();
  const prior = { pages: structuredClone(d.pages), index: d.index, changed: d.changed };
  change(d, d.pages[d.index]);
  d.changed = true;
  d.undo.push(prior);
  if (d.undo.length > 25) d.undo.shift();
  render();
}
function rotatedPoint([x, y]) {
  return [1 - y, x];
}
function rotatePage() {
  pdfChange((d, p) => {
    p.rotation = (p.rotation + 90) % 360;
    for (const mark of p.marks) {
      if (mark.points) mark.points = mark.points.map(rotatedPoint);
      else mark.at = rotatedPoint(mark.at);
    }
  });
}
function removePage() {
  if (draft().pages.length < 2) return;
  pdfChange((d) => {
    d.pages.splice(d.index, 1);
    d.index = Math.min(d.index, d.pages.length - 1);
  });
}
function movePage(from, to) {
  if (from === to || from < 0 || to < 0 || to >= draft().pages.length || from >= draft().pages.length)
    return;
  pdfChange((d) => {
    const [page] = d.pages.splice(from, 1);
    d.pages.splice(to, 0, page);
    d.index = to;
  });
}
function pdfButton(label, action, symbol, disabled = false, selected = false) {
  return `<button type="button" class="button small ${selected ? "chosen" : ""}" data-action="${action}" ${disabled ? "disabled" : ""}>
    ${icon(symbol)}${label}</button>`;
}
function pdfSelect(index) {
  draft().index = index;
  renderPdf();
}
function renderPdf() {
  const d = draft(),
    view = $("#view");
  if (!d) {
    view.replaceChildren(
      placeholder("document", "Sestavení PDF", "Otevřete první dokument.", "open", "Otevřít"),
    );
    return;
  }
  const item = d.pages[d.index],
    doc = docMap.get(item.id),
    raw = doc.pages[item.index];
  const old = $(".pdf-board"),
    key = [item.id, item.index, item.rotation].join("/");
  const restore = old?.dataset.key === key;
  const scale = restore ? d.zoom / Number(old.dataset.zoom) : 1;
  const top = restore ? old.scrollTop * scale : 0,
    left = restore ? old.scrollLeft * scale : 0;
  const thumbs = $(".pdf-pages")?.scrollTop || 0;
  $("#doc-meta").textContent = [
    "Sestava PDF",
    "Strana " + (d.index + 1) + " z " + d.pages.length,
    "Zdroj " + doc.name,
    "str. " + (item.index + 1),
  ].join(" · ");
  const sideways = item.rotation % 180 !== 0;
  const w = sideways ? raw.height : raw.width,
    h = sideways ? raw.width : raw.height;
  const first = d.index === 0,
    last = d.index === d.pages.length - 1;
  view.innerHTML = `<div class="pdf-tools">
    ${pdfButton("Vložit", "pdf-add", "plus")}
    ${pdfButton("Dříve", "pdf-prev", "chevronLeft", first)}
    ${pdfButton("Později", "pdf-next", "chevronRight", last)}
    ${pdfButton("Otočit", "pdf-rotate", "rotate")}
    ${pdfButton("Vyřadit", "pdf-remove", "trash", first && last)}
    <span class="tool-divider"></span>
    ${pdfButton("Zvýraznit", "pdf-highlight", "pen", false, d.tool === "highlight")}
    ${pdfButton("Komentář", "pdf-comment", "note", false, d.tool === "comment")}
    ${pdfButton("Zpět", "pdf-undo", "undo", !d.undo.length)}
    <button class="button primary small" data-action="pdf-save">${icon("download")}Uložit PDF</button></div>
    <div class="pdf-layout">
      <div class="pdf-pages">${d.pages
        .map((p, i) => {
          const src = docMap.get(p.id);
          return `<button draggable="true" class="pdf-thumb ${i === d.index ? "chosen" : ""}" data-page-index="${i}" title="${esc(src.name)} · strana ${p.index + 1}">
          <span>${i + 1}</span><img loading="lazy" draggable="false" alt="" style="transform:rotate(${p.rotation}deg)" src="${esc(fileURL(src.pages[p.index].image))}">
          <small>${esc(src.name)}</small></button>`;
        })
        .join("")}</div>
      <div class="scroller pdf-board" data-key="${key}" data-zoom="${d.zoom}"><div id="pdf-paper" class="paper tool-${d.tool}" style="width:${d.zoom * 100}%;aspect-ratio:${w}/${h}">
        <img draggable="false" src="${esc(fileURL(raw.image))}" alt="Strana ${d.index + 1}" style="width:${(100 * raw.width) / w}%;height:${(100 * raw.height) / h}%;transform:translate(-50%,-50%) rotate(${item.rotation}deg)">
        <svg id="pdf-marks" viewBox="0 0 1000 1000" preserveAspectRatio="none"></svg></div></div>
      <aside class="pdf-notes"><b>Strana ${d.index + 1} z ${d.pages.length}</b><p>${esc(doc.name)} · ${item.index + 1}</p>
        <div class="inline-actions">${pdfButton("", "pdf-minus", "minus", d.zoom <= 0.5)}<span>${Math.round(d.zoom * 100)} %</span>${pdfButton("", "pdf-plus", "plus", d.zoom >= 3)}</div>
        <p>${d.tool === "highlight" ? "Táhněte přes text ve směru řádku." : d.tool === "comment" ? "Klikněte na místo pro komentář." : "Přetažením miniatury změníte pořadí."}</p>
        <button class="button small" data-action="pdf-open">${icon("compare")}Otevřít sestavu v OCR</button>
        ${d.changed ? '<button class="button small reset-pdf" data-action="pdf-reset">Zahodit úpravy PDF</button>' : ""}
        <h4>Poznámky · ${item.marks.length}</h4>
        ${item.marks
          .map(
            (
              m,
              i,
            ) => `<div class="note-row"><button data-note="${i}">${m.kind === "comment" ? esc(m.text) : "Zvýraznění"}</button>
        <button aria-label="Odstranit poznámku" data-delete-mark="${i}">${icon("x")}</button></div>`,
          )
          .join("")}</aside></div>`;
  const selected = $(".pdf-thumb.chosen");
  $(".pdf-pages").scrollTop = thumbs;
  selected.scrollIntoView({ block: "nearest" });
  $(".pdf-board").scrollTo(left, top);
  for (const [index, mark] of item.marks.entries()) drawMark(mark, index);
  bindBoard(item);
}
function drawMark(mark, index) {
  if (mark.kind === "highlight") {
    const points = mark.points.map(([x, y]) => [x * 1000, y * 1000].join(",")).join(" ");
    const shape = svgTag("polygon", { points, class: "stroke", "data-index": index });
    $("#pdf-marks").append(shape);
    return shape;
  }
  const b = document.createElement("button");
  b.append(iconNode("note"));
  b.className = "comment-pin";
  b.title = mark.text;
  b.style.left = mark.at[0] * 100 + "%";
  b.style.top = mark.at[1] * 100 + "%";
  b.dataset.note = index;
  $("#pdf-paper").append(b);
}
function confine(n) {
  return Math.min(1, Math.max(0, n));
}
function chisel(start, end) {
  const top = [],
    bottom = [];
  if (start[0] > end[0]) [start, end] = [end, start];
  for (let i = 0; i <= 12; i++) {
    const t = i / 12,
      x = start[0] + (end[0] - start[0]) * t,
      y = start[1] + (end[1] - start[1]) * t;
    const wave = 0.0014 * Math.sin(i * 1.72) + 0.0006 * Math.cos(i * 0.61);
    top.push([confine(x + 0.005), confine(y - 0.01 + wave)]);
    bottom.unshift([confine(x - 0.005), confine(y + 0.011 + wave * 0.72)]);
  }
  return { kind: "highlight", points: [...top, ...bottom] };
}
function commentAt(at, index) {
  const item = draft().pages[draft().index];
  toolDialog(
    "Komentář",
    `<textarea id="note-content" class="search" rows="5" maxlength="4000" placeholder="Napsat komentář…">${esc(item.marks[index]?.text)}</textarea>
    <button class="button primary" id="commit-note">Uložit komentář</button>`,
  );
  $("#note-content").focus();
  $("#commit-note").onclick = () => {
    const text = $("#note-content").value.trim();
    if (!text) return;
    closeDialog();
    pdfChange((d, p) => {
      if (index == null) p.marks.push({ kind: "comment", at, text });
      else p.marks[index].text = text;
      d.tool = "move";
    });
  };
}
function bindThumbnails(d) {
  let dragged;
  for (const thumb of $$(".pdf-thumb")) {
    const idx = +thumb.dataset.pageIndex;
    thumb.onclick = () => pdfSelect(idx);
    thumb.ondragstart = (e) => {
      dragged = idx;
      e.dataTransfer.setData("text/plain", String(idx));
    };
    thumb.ondragend = () => {
      dragged = null;
      thumb.classList.remove("drop-here");
    };
    thumb.ondragover = (e) => {
      e.preventDefault();
      thumb.classList.add("drop-here");
    };
    thumb.ondragleave = () => thumb.classList.remove("drop-here");
    thumb.ondrop = (e) => {
      e.preventDefault();
      if (Number.isInteger(dragged)) movePage(dragged, idx);
    };
    thumb.oncontextmenu = (e) => {
      d.index = idx;
      renderPdf();
      menuAt(e, [
        ["Vložit stránky za tuto", insertDialog],
        ["Otočit stránku", rotatePage],
        ["Vyřadit ze sestavy", removePage],
      ]);
    };
  }
}
function bindBoard(item) {
  const d = draft(),
    paper = $("#pdf-paper");
  let start, preview;
  function point(evt) {
    const rect = paper.getBoundingClientRect();
    return [
      confine((evt.clientX - rect.left) / rect.width),
      confine((evt.clientY - rect.top) / rect.height),
    ];
  }
  paper.onpointerdown = (e) => {
    if (e.button !== 0 || e.target.closest("button")) return;
    if (d.tool === "comment") return commentAt(point(e));
    if (d.tool !== "highlight") return;
    e.preventDefault();
    start = point(e);
    paper.setPointerCapture(e.pointerId);
  };
  paper.onpointermove = (e) => {
    if (!start) return;
    preview?.remove();
    preview = drawMark(chisel(start, point(e)), -1);
  };
  paper.onpointercancel = () => {
    start = null;
    preview?.remove();
  };
  paper.onpointerup = (e) => {
    if (!start) return;
    const end = point(e);
    if (Math.hypot(end[0] - start[0], end[1] - start[1]) > 0.008)
      pdfChange((d, p) => p.marks.push(chisel(start, end)));
    start = null;
    preview?.remove();
  };
  paper.ondblclick = (e) => {
    if (d.tool === "move" && !e.target.closest("button")) commentAt(point(e));
  };
  paper.oncontextmenu = (e) =>
    menuAt(e, [
      ["Přidat komentář", () => commentAt(point(e))],
      ["Zvýrazňovač", actions["pdf-highlight"]],
      ["Otočit stránku", rotatePage],
    ]);
  bindThumbnails(d);
  for (const btn of $$("[data-delete-mark]"))
    btn.onclick = () => pdfChange((d, p) => p.marks.splice(+btn.dataset.deleteMark, 1));
  for (const btn of $$("[data-note]"))
    btn.onclick = () => {
      const index = +btn.dataset.note,
        mark = item.marks[index];
      if (mark.kind === "comment") commentAt(mark.at, index);
      else {
        const area = $('.stroke[data-index="' + index + '"]');
        area.scrollIntoView({ block: "center" });
        area.animate([{ opacity: 0.15 }, { opacity: 1 }, { opacity: 0.5 }], { duration: 900 });
      }
    };
}
function insertDialog() {
  toolDialog(
    "Vložit stránky",
    `<div class="find-form">
    <button class="button" id="new-pdf-source">${icon("folderOpen")}Přidat ze souborů</button>
    <label>Otevřený dokument<select id="insert-source" class="select">
    ${[...docMap.values()]
      .filter((d) => !d.sample || d.id === state.id)
      .map((d) => `<option value="${esc(d.id)}">${esc(d.name)} · ${d.pages.length} str.</option>`)
      .join("")}
    </select></label>
    <label>Strany<input id="insert-range" class="search" placeholder="Všechny nebo např. 1, 3–5"></label>
    <label>Umístění<select id="insert-where" class="select"><option value="after">Za vybranou stranu</option><option value="end">Na konec</option><option value="start">Na začátek</option></select></label>
    <button class="button primary" id="commit-insert">Vložit stránky</button></div>`,
  );
  $("#insert-source").value =
    [...docMap.values()].find((d) => !d.sample && d.id !== state.id)?.id || state.id;
  function insert(pages) {
    const d = draft(),
      dest = $("#insert-where").value;
    if (!pages.length || d.pages.length + pages.length > 200)
      throw Error("Sestava může obsahovat 1 až 200 stran.");
    closeDialog();
    pdfChange((d) => {
      d.index = dest === "end" ? d.pages.length : dest === "start" ? 0 : d.index + 1;
      d.pages.splice(d.index, 0, ...pages);
    });
  }
  $("#commit-insert").onclick = () => {
    const source = docMap.get($("#insert-source").value),
      range = $("#insert-range").value.trim();
    try {
      if (!range) return insert(draftPages(source));
      const pages = [];
      for (const token of range.split(",")) {
        const part = token.trim().match(/^(\d+)(?:\s*[-–]\s*(\d+))?$/);
        if (!part) throw Error("Zadejte čísla stran oddělená čárkou nebo rozsah.");
        const from = +part[1],
          to = +(part[2] || part[1]);
        if (from < 1 || to > source.pages.length || to < from)
          throw Error("Zkontrolujte rozsah stran dokumentu.");
        for (let i = from - 1; i < to; i++)
          pages.push({ id: source.id, index: i, rotation: 0, marks: [] });
      }
      insert(pages);
    } catch (e) {
      $("#tool-error").textContent = e.message;
    }
  };
  $("#new-pdf-source").onclick = () => $("#pdf-picker").click();
  $("#pdf-picker").onchange = async (e) => {
    const files = [...e.target.files];
    e.target.value = "";
    if (!files.length) return;
    const pages = [];
    const d = $("#dialog"),
      sourceButton = $("#new-pdf-source"),
      owner = current();
    $("#new-pdf-source").disabled = $("#commit-insert").disabled = true;
    try {
      for (const file of files) {
        const doc = await json("import", { filename: file.name }, { method: "POST", body: file });
        addDoc(doc);
        pages.push(...draftPages(doc));
      }
      if (d.open && sourceButton.isConnected && owner === current()) insert(pages);
    } catch (err) {
      if (d.open && sourceButton.isConnected) $("#tool-error").textContent = err.message;
    } finally {
      if (sourceButton.isConnected) sourceButton.disabled = $("#commit-insert").disabled = false;
    }
  };
}
async function compose(open) {
  if (state.busy) return;
  const d = draft(),
    doc = current();
  setBusy("Sestavuji PDF");
  try {
    const response = await request(
      "pdf",
      { open: Number(open) },
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pages: d.pages }),
      },
    );
    if (open) {
      const data = await response.json();
      addDoc(data);
      setDoc(data.id);
    } else await saveFile(response, nameParts(doc.name)[0] + "-upraveno.pdf");
  } finally {
    setBusy("");
  }
}
function toggleTool(tool) {
  const d = draft();
  d.tool = d.tool === tool ? "move" : tool;
  renderPdf();
}
Object.assign(actions, {
  "pdf-reset": () => {
    if (confirm("Zahodit změny sestavy včetně poznámek a načíst původní stránky?")) {
      delete current().pdf;
      render();
    }
  },
  "pdf-add": insertDialog,
  "pdf-rotate": rotatePage,
  "pdf-remove": removePage,
  "pdf-prev": () => movePage(draft().index, draft().index - 1),
  "pdf-next": () => movePage(draft().index, draft().index + 1),
  "pdf-comment": () => toggleTool("comment"),
  "pdf-highlight": () => toggleTool("highlight"),
  "pdf-undo": () => {
    const d = draft();
    if (d.undo.length) {
      Object.assign(d, d.undo.pop());
      render();
    }
  },
  "pdf-plus": () => {
    draft().zoom += 0.25;
    renderPdf();
  },
  "pdf-minus": () => {
    draft().zoom -= 0.25;
    renderPdf();
  },
  "pdf-save": () => compose(false),
  "pdf-open": () => compose(true),
});
