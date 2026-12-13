"use strict";

function bindAreaSelection(left, page) {
  const paper = $(".paper", left);
  const control = gridButton("Doplnit řádek", toggle, "plus");
  control.id = "new-line";
  control.title = "Vyznačit tažením řádek, který oba motory vynechaly";
  control.setAttribute("aria-pressed", "false");
  $(".source .panel-head").append(control);
  const frame = gridNode("div", "area-frame");
  let start,
    active = false;
  function toggle() {
    active = !active;
    control.setAttribute("aria-pressed", String(active));
    control.lastChild.textContent = active ? "Zrušit výběr" : "Doplnit řádek";
    paper.classList.toggle("select-area", active);
    frame.remove();
    start = null;
    $(".source .panel-tag").textContent = active ? "Táhněte přes řádek" : nameParts(current().name)[1];
  }
  function point(e) {
    const bounds = paper.getBoundingClientRect();
    const relative = (v, w) => Math.min(1, Math.max(0, v / w));
    return [
      relative(e.clientX - bounds.left, bounds.width),
      relative(e.clientY - bounds.top, bounds.height),
    ];
  }
  function area(e) {
    const [x, y] = point(e),
      [a, b] = start;
    return [Math.min(x, a), Math.min(y, b), Math.max(x, a), Math.max(y, b)];
  }
  paper.onpointerdown = (e) => {
    if (!active || e.button !== 0 || !e.isPrimary) return;
    e.preventDefault();
    paper.setPointerCapture(e.pointerId);
    start = point(e);
    paper.append(frame);
    paper.onpointermove(e);
  };
  paper.onpointermove = (e) => {
    if (!start || !e.isPrimary) return;
    const [x, y, u, v] = area(e);
    Object.assign(frame.style, {
      left: x * 100 + "%",
      top: y * 100 + "%",
      width: (u - x) * 100 + "%",
      height: (v - y) * 100 + "%",
    });
  };
  paper.onpointercancel = () => {
    start = null;
    frame.remove();
  };
  paper.onpointerup = (e) => {
    if (!start || !e.isPrimary) return;
    const box = area(e).map((v, i) => Math.round(v * (i % 2 ? page.height : page.width)));
    frame.remove();
    start = null;
    if (Math.min(box[2] - box[0], box[3] - box[1]) < 4) {
      report("Tažením vyberte celý chybějící řádek v předloze.");
      return;
    }
    toggle();
    report();
    newAreaDialog(box);
  };
}
function newAreaDialog(box) {
  const page = result();
  toolDialog(
    "Doplnit vynechaný řádek",
    `<div class="area-editor">
      <div class="crop-frame"><canvas role="img" aria-label="Vybraný řádek v předloze" class="cell-crop"></canvas></div>
      <label for="insert-at">Umístění ve výstupu</label><select class="select" id="insert-at"></select>
      <form class="cell-form" id="insert-row"><label for="area-text">Přepis jednoho řádku</label>
      <input class="search" autocomplete="off" id="area-text" maxlength="16000" required/>
      <button class="button small primary" type="submit">Schválit a vložit</button></form></div>`,
  );
  cellCrop($(".area-editor canvas"), { box });
  const select = $("#insert-at"),
    input = $("#area-text"),
    form = $("#insert-row");
  const middle = (box[1] + box[3]) / 2;
  let next = -1;
  for (const [i, block] of page.blocks.entries()) {
    if (next < 0 && (block.box[1] + block.box[3]) / 2 > middle) next = i;
    const name =
      block.type === "table" ? "tabulka " + (block.table_index + 1) : block.text.slice(0, 55);
    select.add(new Option("Před · " + name, i));
  }
  select.add(new Option("Na konec stránky", page.blocks.length));
  select.value = String(next < 0 ? page.blocks.length : next);
  const overlaps = page.lines.some(
    (l) => l.box[2] > box[0] && l.box[0] < box[2] && l.box[3] > box[1] && l.box[1] < box[3],
  );
  if (overlaps)
    form.before(
      gridNode(
        "p",
        "cell-hint",
        "Výřez zasahuje do existujícího přepisu. Ověřte, že text nevložíte dvakrát.",
      ),
    );
  attachReread(form, input, { area: box });
  form.onsubmit = async (e) => {
    e.preventDefault();
    const position = Number(select.value);
    try {
      await saveChanges([{ page: state.page, area: box, position, text: input.value }]);
      closeDialog();
      selectLine(result().blocks[position].line_ids[0], true);
      announce("Nový řádek byl vložen.");
    } catch (error) {
      if ($("#tool-error")) $("#tool-error").textContent = error.message;
    }
  };
  form.querySelector("[data-recheck]").click();
  input.focus();
}
