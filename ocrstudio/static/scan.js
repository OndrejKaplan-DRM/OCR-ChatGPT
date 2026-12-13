"use strict";

let activeScan = null,
  playback = null;
const levels = { regions: "Oblasti", words: "Slova", symbols: "Znaky" };
function scanTrace() {
  return current()?.traces?.[state.page];
}
function stopPlayback() {
  clearInterval(playback);
  playback = null;
}
function renderScan() {
  stopPlayback();
  const page = currentPage(),
    trace = scanTrace(),
    view = $("#view");
  if (!trace || !page) {
    view.replaceChildren(
      placeholder(
        "scan",
        "Průběh rozpoznání",
        "Spusťte OCR pro časový záznam oblastí, slov a znaků.",
        page ? "recognize" : "open",
        page ? "Rozpoznat stránku" : "Otevřít dokument",
      ),
    );
    return;
  }
  view.innerHTML = `<div class="scan-layout">
    <div class="scan-stage scroller"><div class="scan-paper"><img src="${esc(fileURL(page.image))}" alt="Procházená strana">
      <svg viewBox="0 0 ${page.width} ${page.height}" id="trace-boxes"></svg></div></div>
    <div class="trace-info"><div class="scan-state"><span class="live-dot"></span>
      <b id="scan-mode"></b><span id="scan-time"></span></div>
      <h3 id="scan-stage"></h3><div id="scan-detail"></div>
      <div class="trace-controls"><select id="granularity" class="select" aria-label="Podrobnost">
      ${Object.entries(levels)
        .map(([v, n]) => `<option value="${v}">${n}</option>`)
        .join("")}</select>
      <button class="button small" id="play-trace"></button>
      <button class="button small" id="finish-scan">${activeScan ? "Zastavit" : "Zobrazit výsledek"}</button></div>
      <input id="trace-seek" aria-label="Krok záznamu" type="range" min="0" max="0" value="0">
      <div id="trace-count"></div><div id="trace-events"></div></div></div>`;
  $("#granularity").value = trace.level;
  $("#granularity").onchange = (e) => {
    trace.level = e.target.value;
    filterTrace(trace);
    trace.cursor = 0;
    paintTrace(trace);
  };
  $("#trace-seek").oninput = (e) => {
    trace.cursor = Number(e.target.value);
    stopPlayback();
    paintTrace(trace);
  };
  $("#play-trace").onclick = () => {
    if (playback) {
      stopPlayback();
      paintTrace(trace);
    } else playTrace(trace);
  };
  $("#finish-scan").onclick = () => {
    if (activeScan) {
      activeScan.abort();
      return;
    }
    setTab("compare");
  };
  paintTrace(trace);
  if (activeScan || trace.auto) playTrace(trace);
  trace.auto = false;
}
function keepEvent(event, level) {
  if (event.step.endsWith("· znak")) return level === "symbols";
  if (event.step.endsWith("· slovo")) return level !== "regions";
  return true;
}
function filterTrace(trace) {
  trace.visible = trace.events.filter((e) => keepEvent(e, trace.level));
}
function paintTrace(trace) {
  const target = $("#trace-boxes");
  if (!target || scanTrace() !== trace) return;
  const list = trace.visible,
    cursor = trace.cursor;
  const focused = list[cursor],
    latest = trace.events.at(-1);
  const phase = trace.phase || latest;
  $("#scan-mode").textContent = trace.running
    ? "Probíhá OCR"
    : trace.failed
      ? "Přerušeno"
      : "Záznam OCR";
  $(".live-dot").classList.toggle("running", trace.running);
  $("#scan-stage").textContent = trace.running
    ? phase?.step || "Připravuji stránku"
    : focused?.step || "Zpracování dokončeno";
  $("#scan-time").textContent = trace.running
    ? num((performance.now() - trace.started) / 1000) + " s"
    : num((trace.ms || 0) / 1000) + " s";
  $("#scan-detail").textContent = focused?.box ? focused.step + "  ·  " + focused.text : "";
  $("#trace-count").textContent =
    "Strana " +
    (state.page + 1) +
    "  ·  Krok " +
    (list.length ? cursor + 1 : 0) +
    " / " +
    list.length +
    "  ·  " +
    num((focused?.ms || 0) / 1000) +
    " s";
  $("#play-trace").textContent = playback ? "Pozastavit" : "Přehrát";
  $("#trace-seek").max = String(Math.max(0, list.length - 1));
  $("#trace-seek").value = String(cursor);
  const group = document.createDocumentFragment();
  for (const entry of list.slice(Math.max(0, cursor - 20), cursor + 1)) {
    if (!entry.box) continue;
    const [x, y, x2, y2] = entry.box,
      selected = entry === focused;
    group.append(
      svgTag("rect", {
        x,
        y,
        width: Math.max(1, x2 - x),
        height: Math.max(1, y2 - y),
        class: (selected ? "scanning " : "") + (entry.step.includes("ověřit") ? "suspect" : ""),
        "vector-effect": "non-scaling-stroke",
      }),
    );
  }
  target.replaceChildren(group);
  const rows = document.createDocumentFragment();
  for (let i = cursor; i >= Math.max(0, cursor - 6); i--) {
    const entry = list[i];
    if (!entry) continue;
    const row = document.createElement("button");
    row.dataset.seek = String(i);
    const time = document.createElement("time");
    time.textContent = num(entry.ms / 1000) + " s";
    const step = document.createElement("span");
    step.textContent = entry.step;
    const text = document.createElement("b");
    text.textContent = entry.text;
    row.append(time, step, text);
    rows.append(row);
  }
  $("#trace-events").replaceChildren(rows);
  $("#trace-events").onclick = (e) => {
    const row = e.target.closest("[data-seek]");
    if (row) {
      stopPlayback();
      trace.cursor = Number(row.dataset.seek);
      paintTrace(trace);
    }
  };
}
function playTrace(trace) {
  stopPlayback();
  if (!trace.running && trace.cursor >= trace.visible.length - 1) trace.cursor = 0;
  playback = setInterval(
    () => {
      if (trace !== scanTrace() || state.tab !== "scan") {
        stopPlayback();
        return;
      }
      const backlog = trace.visible.length - 1 - trace.cursor;
      if (backlog > 0) trace.cursor += trace.running ? Math.max(1, Math.ceil(backlog / 25)) : 1;
      else if (!trace.running) stopPlayback();
      paintTrace(trace);
    },
    trace.level === "symbols" ? 75 : 135,
  );
}
async function scanPage(doc, index, options, replace) {
  const trace = {
    events: [],
    visible: [],
    cursor: 0,
    level: "words",
    started: performance.now(),
    running: true,
  };
  doc.traces ??= {};
  doc.traces[index] = trace;
  state.page = index;
  state.tab = "scan";
  state.line = state.region = null;
  setBusy("Rozpoznávám " + (index + 1) + " / " + doc.pages.length);
  const response = await request(
    "recognize",
    {
      id: doc.id,
      page: index,
      languages: options.languages,
      stream: 1,
      revision: doc.revision,
      replace: Number(replace),
      deskew: Number(options.deskew),
      second: Number(options.second),
    },
    { method: "POST", signal: activeScan.signal },
  );
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "",
    complete = false;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const text of lines) {
      if (!text) continue;
      const event = JSON.parse(text);
      trace.ms = event.ms;
      if (event.error) throw Error(event.error);
      if (event.result) {
        doc.results[index] = event.result;
        doc.revision = event.revision;
        doc.can_undo = event.can_undo;
        doc.can_redo = event.can_redo;
        complete = true;
        continue;
      }
      if (!event.box) trace.phase = event;
      trace.events.push(event);
      if (keepEvent(event, trace.level)) trace.visible.push(event);
    }
  }
  if (!complete) throw Error("Spojení se přerušilo před dokončením OCR.");
  trace.running = false;
  trace.auto = true;
}
async function recognize(all = false) {
  const doc = current();
  if (!doc || state.busy || !readyForOutput()) return;
  const origin = state.tab;
  const pages = all ? doc.pages.map((_, i) => i).filter((i) => !doc.results[i]) : [state.page];
  const replace = pages.some(
    (i) => doc.results[i]?.engines.includes("Office") || doc.results[i]?.lines.some((l) => l.original),
  );
  if (
    replace &&
    !confirm("Nové OCR nahradí schválené úpravy nebo původní text na stránce. Pokračovat?")
  )
    return;
  const options = { ...state.config };
  report();
  activeScan = new AbortController();
  try {
    for (const page of pages) await scanPage(doc, page, options, replace);
    doc.edited = doc.results.some((p) => p?.lines.some((l) => l.original));
    announce("Rozpoznání dokončeno");
    if (origin === "export") state.tab = "export";
  } catch (e) {
    const trace = scanTrace();
    if (trace) {
      trace.failed = true;
      trace.running = false;
    }
    // An abort may race a completed commit. Re-read the authoritative revision.
    try {
      Object.assign(doc, await json("document", { id: doc.id }));
    } catch {}
    report(
      e.name === "AbortError" ? "Rozpoznání zastaveno. Dokončené strany zůstaly uložené." : e.message,
    );
  } finally {
    activeScan = null;
    setBusy("");
  }
}
