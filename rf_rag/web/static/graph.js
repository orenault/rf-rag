"use strict";
let view, diagramRequest = 0, zoom = 1, historyNodes = [];
let focusedLink, drawing = Promise.resolve();
const definition = id => byId.get(id) || view?.nodes.find(n => n.id === id)?.definition;
const action = (label, fn) => {
  const button = el("button", "secondary", t(label));
  button.onclick = fn;
  return button;
};
function saveFile(name, content, mime = "text/plain") {
  const url = URL.createObjectURL(new Blob([content], {type:mime + ";charset=utf-8"}));
  const link = el("a");
  link.download = name;
  link.href = url;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function showGraph(id, remember = true) {
  if (remember && selected && selected !== id) historyNodes.push(selected);
  selected = id;
  if (active !== "graph") openTab("graph");
  else loadGraph();
}
function graphRow(n, subtitle, count) {
  return line(n.name, subtitle, count == null ? badge(n.kind) : badge("ok", count),
              () => showGraph(n.id));
}
function graphNode(n) {
  return el("div", "title", el("div", "", el("h3", "", n.name),
    el("span", "sub", [n.parent, n.version, path(n)].filter(Boolean).join(" · "))),
    el("div", "tools", action("explore", () => n.kind === "project" ? changeProject(n.project,"explore") : navigate(n.id)),
      action("focus", () => showGraph(n.id))));
}
function inspectLink(edge) {
  focusedLink = edge;
  const from = definition(edge.caller), to = definition(edge.target);
  const sites = edge.sites.map(s => line(s.name, path(from, s.line), badge(s.role, s.role)));
  $("inspect").replaceChildren(el("div", "endpoints", graphNode(from), el("span", "arrow", "→"),
    graphNode(to)), edge.kind === "contains" ? el("p", "sub", t("contains")) : block("sites", sites),
    action("clear", () => inspectNode(selected)));
  highlight([edge.caller, edge.target], [edge.key]);
}
function inspectNode(id) {
  focusedLink = null;
  const n = definition(id);
  const links = view.links.filter(e => [e.caller, e.target].includes(id));
  const linked = new Set([id]);
  const rows = links.map(e => {
    linked.add(e.caller); linked.add(e.target);
    return line(definition(e.caller).name + " → " + definition(e.target).name,
      e.kind === "contains" ? path(definition(e.target)) : e.sites.map(s => path(definition(e.caller), s.line)).join(" · "),
      e.kind === "contains" ? badge("suite", t("contains")) : badge("ok", e.sites.length), () => inspectLink(e));
  });
  const pending = view.pending.filter(e => e.caller === id);
  $("inspect").replaceChildren(graphNode(n));
  if (rows.length) $("inspect").append(block("links", rows));
  else $("inspect").append(el("p", "sub", t("isolated")));
  if (pending.length) $("inspect").append(block("pending", pending.map(e =>
    line(e.name, path(n, e.line), badge(e.status)))));
  if (view.truncated) $("inspect").prepend(el("p", "sub", t("truncated")));
  highlight([...linked], links.map(e => e.key));
}
function highlight(nodes, edges) {
  const canvas = $("canvas");
  for (const item of canvas.querySelectorAll("[data-node],[data-edge]")) {
    const on = nodes.includes(item.dataset.node) || edges.includes(item.dataset.edge);
    item.classList.toggle("muted", !on && (!!focusedLink || $("layout").value === "auto"));
    item.classList.toggle("chosen", on && !!focusedLink);
    item.setAttribute("aria-pressed", String(on));
  }
}
function bindGraphic(item, name, click) {
  item.setAttribute("role", "button");
  item.setAttribute("tabindex", "0");
  item.setAttribute("aria-label", name);
  item.onclick = click;
  item.onkeydown = e => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); click(); }
  };
}
function attachGraph(svg) {
  const nodes = new Map(view.nodes.map(n => [n.key, n.id]));
  const links = new Map(view.links.map(e => [e.key, e]));
  for (const shape of svg.querySelectorAll("g.node")) {
    const id = shape.dataset.node || nodes.get(shape.id.match(/-flowchart-(n\d+)-\d+$/)?.[1]);
    if (!id) continue;
    shape.dataset.node = id;
    shape.classList.toggle("central", id === selected);
    const n = definition(id);
    bindGraphic(shape, n.name + " · " + path(n), () => id === selected ? inspectNode(id) : showGraph(id));
  }
  for (const edge of svg.querySelectorAll("path.flowchart-link")) {
    const site = links.get(edge.getAttribute("data-id"));
    if (!site) continue;
    edge.dataset.edge = site.key;
    const hit = edge.cloneNode(false);
    hit.removeAttribute("id");
    hit.removeAttribute("data-edge");
    hit.removeAttribute("marker-end");
    hit.removeAttribute("marker-start");
    hit.setAttribute("class", "hit");
    hit.setAttribute("aria-hidden", "true");
    const click = () => inspectLink(site);
    hit.onclick = click;
    edge.after(hit);
    bindGraphic(edge, definition(site.caller).name + " → " + definition(site.target).name, click);
  }
  for (const label of svg.querySelectorAll("g.edgeLabel")) {
    const key = label.querySelector("[data-id]")?.getAttribute("data-id");
    if (links.has(key)) label.onclick = () => inspectLink(links.get(key));
  }
  inspectNode(selected);
}
function scale(value) {
  const svg = $("canvas").querySelector("svg");
  if (!svg) return;
  zoom = Math.min(3, Math.max(.4, value));
  const intrinsic = Number(svg.getAttribute("viewBox").split(/\s+/)[2]);
  const min = svg.classList.contains("columns") ? .74 * intrinsic : 260;
  const fit = Math.min(intrinsic, Math.max(min, $("canvas").clientWidth - 24));
  svg.style.maxWidth = "none";
  svg.style.width = Math.max(260, fit * zoom) + "px";
  svg.style.height = "auto";
  $("fit").textContent = t("fit") + " · " + Math.round(100 * zoom) + "%";
}
async function loadGraph() {
  const ticket = ++diagramRequest;
  const canvas = $("canvas");
  $("back").disabled = !historyNodes.length;
  closePicker();
  $("inspect").replaceChildren();
  $("exportGraph").disabled = true;
  $("exportGraph").textContent = t($("layout").value === "auto" ? "exportGraph" : "exportSvg");
  canvas.replaceChildren(el("p", "empty", t(selected ? "loading" : "empty")));
  if (!selected) return;
  try {
    const result = await request("/api/graph/" + selected + "?depth=" + $("depth").value +
      "&structure=true&direction=" + $("direction").value);
    if (ticket !== diagramRequest) return;
    view = result;
    await renderDiagram(ticket);
  } catch {
    if (ticket === diagramRequest) graphError();
  }
}
function graphError() {
  $("canvas").replaceChildren(el("p", "empty", t("renderError")));
  if (view?.focus === selected) inspectNode(selected);
}
async function renderDiagram(ticket) {
  const canvas = $("canvas"), mode = $("layout").value;
  $("exportGraph").textContent = t(mode === "auto" ? "exportGraph" : "exportSvg");
  $("exportGraph").disabled = true;
  const result = view;
  let svg;
  if (mode === "auto") {
    drawing = drawing.catch(() => {}).then(async () => {
      if (ticket !== diagramRequest) return;
      const rendered = await mermaid.render("rfchart" + ticket, result.mermaid);
      if (ticket !== diagramRequest) return;
      // The server emits only generated identifiers and restricted plain-text labels.
      svg = new DOMParser().parseFromString(rendered.svg, "image/svg+xml").documentElement;
      if (svg.localName !== "svg") throw new Error("SVG");
    });
    await drawing;
  } else {
    svg = drawColumns(result, mode);
  }
  if (ticket !== diagramRequest) return;
  canvas.replaceChildren(svg);
  attachGraph(svg);
  scale(1);
  canvas.scrollTo?.(0,0);
  $("exportGraph").disabled = false;
}
function exportDiagram() {
  const name = "rf-rag-" + view.focus;
  if ($("layout").value === "auto") return saveFile(name + ".mmd", view.mermaid);
  const svg = $("canvas").querySelector("svg").cloneNode(true);
  svg.removeAttribute("style");
  const [, , width, height] = svg.getAttribute("viewBox").split(/\s+/);
  svg.setAttribute("width",width);
  svg.setAttribute("height",height);
  svg.querySelectorAll(".hit").forEach(n => n.remove());
  svg.querySelectorAll("[data-node],[data-edge]").forEach(n => {
    for (const attr of ["tabindex","role","aria-pressed","data-node","data-edge"]) n.removeAttribute(attr);
  });
  saveFile(name + ".svg",new XMLSerializer().serializeToString(svg),"image/svg+xml");
}
function bindGraph() {
  mermaid.initialize({startOnLoad:false, securityLevel:"strict", theme:"base",
    flowchart:{htmlLabels:false, useMaxWidth:false, curve:"basis", nodeSpacing:32, rankSpacing:62},
    themeVariables:{fontFamily:"Segoe UI, sans-serif", fontSize:"15px", lineColor:"#476977"}});
  $("depth").onchange = $("direction").onchange = loadGraph;
  $("layout").onchange = () => {
    if ($("exportGraph").disabled || !view || view.focus !== selected) return loadGraph();
    const ticket = ++diagramRequest;
    renderDiagram(ticket).catch(() => { if (ticket === diagramRequest) graphError(); });
  };
  $("back").onclick = () => showGraph(historyNodes.pop(), false);
  $("zoomIn").onclick = () => scale(zoom + .2);
  $("zoomOut").onclick = () => scale(zoom - .2);
  $("fit").onclick = () => scale(1);
  $("exportGraph").onclick = exportDiagram;
}
