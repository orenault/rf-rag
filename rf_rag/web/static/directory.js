"use strict";

const pageSize = 30;
let pageOffset = 0, searchTicket = 0, focusTicket = 0, searchTimer, focusTimer, choices = [], cursor = -1;
let byId = new Map();

function pager(total, offset, change) {
  const bar = el("div", "pager");
  const button = (label, glyph, next, disabled) => {
    const b = el("button", "secondary", glyph);
    b.title = t(label);
    b.setAttribute("aria-label", t(label));
    b.disabled = disabled;
    b.onclick = () => change(next);
    return b;
  };
  const range = total ? (offset + 1) + "–" + Math.min(total, offset + pageSize) + " / " + total : "0";
  const count = el("span", "range", range);
  count.setAttribute("aria-live", "polite");
  bar.append(count);
  if (total > pageSize) bar.append(button("previous", "‹", offset - pageSize, offset === 0),
    button("next", "›", offset + pageSize, offset + pageSize >= total));
  return bar;
}

function paged(items, render) {
  const section = el("div", "page");
  function show(offset) {
    section.replaceChildren(...items.slice(offset, offset + pageSize).map(render));
    if (items.length > pageSize) section.append(pager(items.length, offset, show));
  }
  show(0);
  return section;
}

function lookup(q, limit, offset = 0, kind = "all", library = "") {
  return request("/api/definitions?" + new URLSearchParams({q, limit, offset, kind, library}));
}

function subtitle(n) {
  return [n.alias, n.parent, n.version || path(n)].filter(Boolean).join(" · ");
}

function markSelection() {
  for (const row of $("rows").querySelectorAll(".item")) {
    row.setAttribute("aria-pressed", row.dataset.id === selected);
  }
}

function showResults(result, preferred) {
  const rows = $("rows");
  rows.replaceChildren();
  rows.scrollTop = 0;
  $("pager").replaceChildren(pager(result.total, pageOffset, offset => searchPage(offset)));
  for (const n of result.items) {
    const row = el("button", "item", el("div", "title", el("strong", "", n.name), badge(n.kind)),
      el("span", "sub", subtitle(n)));
    row.dataset.id = n.id;
    row.title = subtitle(n);
    if (n.usages) row.querySelector(".title").append(el("span", "usage", "↙ " + n.usages));
    row.onclick = () => {
      select(n.id);
      if (window.matchMedia?.("(max-width: 840px)").matches) $("detail").scrollIntoView({block:"start"});
    };
    rows.append(row);
  }
  if (!result.items.length) rows.append(el("p", "empty", t("empty")));
  const id = result.items.some(n => n.id === preferred) ? preferred : result.items[0]?.id;
  select(id);
  if (preferred) rows.querySelector("[aria-pressed=true]")?.scrollIntoView?.({block:"nearest"});
}

function searchPage(offset = 0, preferred = null, delay = 0) {
  const ticket = ++searchTicket;
  clearTimeout(searchTimer);
  pageOffset = offset;
  $("rows").setAttribute("aria-busy", "true");
  const search = async () => {
    try {
      const result = await lookup($("query").value, pageSize, offset, $("type").value, $("scope").value);
      if (ticket === searchTicket) showResults(result, preferred);
    } catch {
      if (ticket === searchTicket) error();
    } finally {
      if (ticket === searchTicket) $("rows").removeAttribute("aria-busy");
    }
  };
  if (delay) searchTimer = setTimeout(search, delay);
  else search();
}

function resetFilters() {
  $("type").value = "all";
  $("scope").disabled = !data.libraries.length;
  $("scope").value = $("query").value = "";
}

function navigate(id) {
  openTab("explore", false);
  revealDefinition(id);
}

function revealDefinition(id) {
  resetFilters();
  const index = data.nodes.findIndex(n => n.id === id);
  searchPage(Math.max(0, Math.floor(index / pageSize)) * pageSize, id);
}

function closePicker() {
  ++focusTicket;
  clearTimeout(focusTimer);
  choices = [];
  cursor = -1;
  $("suggestions").hidden = true;
  $("focus").setAttribute("aria-expanded", "false");
  $("focus").removeAttribute("aria-activedescendant");
  $("focus").value = definition(selected)?.name || "";
}

function setCursor(index) {
  const items = $("suggestions").children;
  if (!choices.length) return;
  cursor = (index + choices.length) % choices.length;
  for (let i = 0; i < choices.length; i++) items[i].setAttribute("aria-selected", i === cursor);
  $("focus").setAttribute("aria-activedescendant", items[cursor].id);
  items[cursor].scrollIntoView?.({block:"nearest"});
}

function suggest(delay = 0) {
  const ticket = ++focusTicket;
  clearTimeout(focusTimer);
  choices = [];
  cursor = -1;
  const input = $("focus"), panel = $("suggestions");
  panel.hidden = true;
  input.setAttribute("aria-expanded", "false");
  input.removeAttribute("aria-activedescendant");
  focusTimer = setTimeout(async () => {
    try {
      const result = await lookup(input.value, 8);
      if (ticket !== focusTicket) return;
      choices = result.items;
      panel.replaceChildren(...choices.map((n, i) => {
        const row = el("div", "item", el("strong", "", n.name), el("span", "sub", subtitle(n)));
        row.id = "choice" + i;
        row.setAttribute("role","option");
        row.onmousedown = e => e.preventDefault();
        row.onclick = () => showGraph(n.id);
        return row;
      }));
      if (!choices.length) panel.append(el("p", "empty", t("empty")));
      panel.hidden = false;
      input.setAttribute("aria-expanded", "true");
      setCursor(0);
    } catch { if (ticket === focusTicket) error(); }
  }, delay);
}

function bindDirectory() {
  $("query").oninput = () => searchPage(0, null, 130);
  $("query").onkeydown = event => {
    if (event.key === "Enter") searchPage();
    if (event.key === "ArrowDown") $("rows").querySelector("button")?.focus();
  };
  $("type").onchange = () => {
    if ($("type").value === "testcase") $("scope").value = "";
    $("scope").disabled = $("type").value === "testcase" || !data.libraries.length;
    searchPage();
  };
  $("scope").onchange = () => searchPage();
  const focus = $("focus");
  focus.onfocus = () => { focus.select(); suggest(); };
  focus.oninput = () => suggest(130);
  focus.onblur = closePicker;
  focus.onkeydown = event => {
    const key = event.key;
    if (key === "Escape") closePicker();
    else if (key === "ArrowUp" || key === "ArrowDown") {
      event.preventDefault();
      if (choices.length) setCursor(cursor + (key === "ArrowUp" ? -1 : 1));
      else suggest();
    } else if (key === "Enter" && choices[cursor]) showGraph(choices[cursor].id);
  };
}
