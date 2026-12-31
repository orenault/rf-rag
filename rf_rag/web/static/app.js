"use strict";
const $ = id => document.getElementById(id);
const tabs = [...document.querySelectorAll("nav button")];
let data, messages, lang, active = "explore", selected, report, checks;
let contextRequest = 0, impactRequest = 0;
const t = key => messages?.[lang || data?.language || "en"]?.[key] || key;

function el(tag, cls, ...children) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...children);
  return node;
}
function badge(status, text = t(status)) {
  return el("span", "pill " + status, text);
}
function stat(n, what) {
  return el("span", "stat", el("b", "", n), t(what));
}
function path(n, line = n.line) {
  return n.source + (line ? ":" + line : "");
}
function option(value, text) {
  return new Option(text, value);
}
async function request(url) {
  if (data && url.startsWith("/api/") && !url.startsWith("/api/workspace")) {
    url += (url.includes("?") ? "&" : "?") + "project=" + data.project;
  }
  const response = await fetch(url);
  if (!response.ok) throw new Error(response.status);
  return response.json();
}
function error() {
  $("notice").textContent = messages ? t("failed") : "Unable to load RF-RAG";
}
function openTab(tab, reveal = true) {
  if (tab !== "graph") closePicker();
  const previous = active;
  active = tab;
  $("page").textContent = t(tab);
  $("notice").textContent = "";
  tabs.forEach(b => {
    const on = b.dataset.tab === tab;
    $(b.dataset.tab).hidden = !on;
    if (on) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  if (tab === "graph") loadGraph();
  if (reveal && tab === "explore" && previous !== "explore" && selected &&
      !$("rows").querySelector("[aria-pressed=true]") && !$("rows").hasAttribute("aria-busy")) {
    revealDefinition(selected);
  }
  if (tab === "stats") renderStats();
  if (tab === "doctor") {
    request("/api/doctor").then(r => { checks = r.checks; renderDoctor(); }).catch(error);
  }
  if (tab === "compare" && !report && !$("versions").querySelector("button").disabled) compare();
}
function line(name, subtitle, right, action) {
  const row = el(action ? "button" : "div", "line",
    el("div", "", el("strong", "", name), el("span", "sub", subtitle)), right);
  if (action) row.onclick = action;
  return row;
}
function link(n, subtitle, score) {
  return line(n.name, subtitle, score || el("span", "arrow", "›"), () => navigate(n.id));
}
function block(label, rows, render = row => row) {
  const title = el("h3", "title", t(label), el("span", "pill", rows.length));
  return el("div", "block", title, paged(rows, render));
}
function signature(n) {
  const args = n.arguments || n.args;
  return el("p", "code", [n.name, ...args].join("    "));
}
function testPath(row) {
  return link(row.test, path(row.test) + " · " + row.path.slice(1).map(item => item.name).join(" → "));
}
// Libdoc HTML can come from an untrusted repository. Rebuild only presentation
// elements; never attach imported nodes, attributes, URLs or event handlers.
const docElements = new Set("p br pre code b strong i em u s sub sup ul ol li dl dt dd blockquote hr h2 h3 h4 h5 h6 table thead tbody tfoot tr th td".split(" "));
const ignoredElements = new Set("script style iframe object embed template noscript form svg math".split(" "));

function documentation(text, library, version) {
  // Plain RF docs, including literal examples, are not HTML.
  if (!library || !/^\s*<(?:p|pre|ul|ol|table|h[1-6]|blockquote|div|code|strong|b|em|i|span|a|br)(?=[\s/>])/i.test(text)) {
    return el("p", "doc", text);
  }
  const doc = el("div", "doc libdoc");
  const source = document.createElement("template");
  source.innerHTML = text; // The template remains detached and inert.
  const keywords = new Map(data.nodes.filter(n => n.kind === "library" && n.parent === library &&
    n.version === version).map(n => [n.name, n.id]));

  function copy(parent, container) {
    for (const child of parent.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) {
        container.append(child.data);
        continue;
      }
      if (child.nodeType !== Node.ELEMENT_NODE || child.namespaceURI !== "http://www.w3.org/1999/xhtml") continue;
      const tag = child.localName;
      if (ignoredElements.has(tag)) continue;
      let target = container;
      if (tag === "a") {
        const href = child.getAttribute("href") || "";
        let id;
        if (href.startsWith("#")) {
          try { id = keywords.get(decodeURIComponent(href.slice(1))); }
          catch { /* Invalid fragments remain plain text. */ }
        }
        if (id) {
          target = el("button", "doc-ref");
          target.type = "button";
          target.onclick = () => navigate(id);
        }
      } else if (docElements.has(tag)) {
        target = el(tag, "");
      }
      if (target !== container) container.append(target);
      copy(child, target);
    }
  }
  copy(source.content, doc);
  return doc;
}

function renderContext(c) {
  const n = c.definition;
  const panel = $("detail");
  panel.replaceChildren(el("div", "title", el("h2", "", n.name), badge(n.kind)),
    el("span", "path", [n.parent, n.version, path(n)].filter(Boolean).join(" · ")));
  panel.append(el("div", "chips", action("showGraph", () => showGraph(n.id))));
  if (n.arguments.length || n.kind === "library") panel.append(signature(n));
  if (n.documentation) panel.append(documentation(n.documentation, n.kind === "library" ? n.parent : null, n.version));
  if (n.translations.length) panel.append(el("div", "chips", ...n.translations.map(
    tr => badge("translation", tr.language.toUpperCase() + " · " + tr.name + " (" + tr.version + ")"))));
  for (const tr of n.translations) {
    if (tr.doc && tr.language === lang) panel.append(documentation(tr.doc, n.parent, n.version));
  }
  if (c.calls.length) panel.append(block("calls", c.calls, e => e.definition
    ? link(e.definition, path(n, e.line) + " · " + e.name)
    : line(e.name, path(n, e.line), badge(e.status))));
  if (n.kind !== "testcase") {
    panel.append(block("usages", c.usages, e => link(e.definition,
      path(e.definition, e.line) + " · " + e.name)));
    panel.append(block("affected", c.tests, testPath));
  }
  if (c.similar.length) panel.append(block("similar", c.similar.map(row =>
    link(row.definition, path(row.definition), badge("ok", Math.round(row.similarity * 100) + "%")))));
}
function select(id) {
  selected = id;
  const ticket = ++contextRequest;
  markSelection();
  const panel = $("detail");
  panel.replaceChildren(el("p", "sub", t("loading")));
  if (!id) {
    panel.replaceChildren(el("p", "empty", t("empty")));
    return;
  }
  request("/api/context/" + id).then(c => {
    if (ticket === contextRequest) renderContext(c);
  }).catch(() => { if (ticket === contextRequest) error(); });
}
function versions() {
  ++impactRequest;
  const choices = data.catalogs.filter(c => c.name === $("library").value).map(c => c.version);
  $("old").replaceChildren(...choices.map(v => option(v, v)));
  $("new").replaceChildren(...choices.map(v => option(v, v)));
  const pin = data.versions[$("library").value.toLowerCase()];
  if (choices.includes(pin)) $("old").value = pin;
  $("new").selectedIndex = choices.length - 1;
  if ($("new").value === $("old").value && choices.length > 1) $("new").selectedIndex = 0;
  $("versions").querySelector("button").disabled = choices.length < 2;
  report = null;
  $("report").replaceChildren();
  if (choices.length < 2) $("report").append(el("p", "empty", t("noVersions")));
}
function renderImpact() {
  const out = $("report");
  out.replaceChildren(el("div", "chips", stat(report.changes.length, "changes"), stat(report.tests.length, "review")));
  const exportReport = format => {
    if (format === "json") return saveFile("rf-rag-impact.json", JSON.stringify(report,null,2), "application/json");
    const fields = ["library","old","new","source","line","call","keyword","status","reason","tests"];
    const rows = report.findings.map(f => [report.library,report.old,report.new,f.source,f.line,f.name,
        f.keyword,f.status,f.reason,f.test_names.join(" | ")]);
    const cell = value => '"' + (/^[\s]*[=+@-]/.test(String(value)) ? "'" : "") +
        String(value).replaceAll('"','""') + '"';
    saveFile("rf-rag-impact.csv", "\ufeff" + [fields,...rows].map(row => row.map(cell).join(",")).join("\r\n"), "text/csv");
  };
  out.firstChild.append(stat(report.breaking, "breaking"), action("JSON", () => exportReport("json")),
    action("CSV", () => exportReport("csv")));
  if (report.issues.length || report.unresolved_calls) out.append(el("p", "sub", t("partial")));
  out.append(paged(report.changes, change => {
    const entry = change.before || change.after;
    const card = el("article", "card report", el("div", "title", el("h2", "", entry.name),
      el("div", "chips", ...change.reasons.map(reason => badge(reason)))));
    const pair = el("div", "pair");
    for (const [v, kw] of [[report.old, change.before], [report.new, change.after]]) {
      const col = el("div", "", el("span", "sub", v), kw ? signature(kw) : el("p", "code", "—"));
      if (kw && change.reasons.includes("documentation")) col.append(documentation(kw.doc, report.library, v));
      if (kw && change.reasons.includes("translation")) {
        for (const tr of kw.translations) col.append(el("p", "sub", tr.language + " · " + tr.name));
      }
      pair.append(col);
    }
    card.append(pair);
    if (change.tests.length) card.append(block("affected", change.tests, testPath));
    if (change.usages.length) card.append(block("usages", report.findings.filter(f => f.keyword === entry.name), f => line(f.name, f.source + ":" + f.line + " · " + f.test_names.join(" · "),
        badge(f.status, t(f.reason)), () => showGraph(f.caller))));
    return card;
  }));
}
async function compare(event) {
  event?.preventDefault();
  const ticket = ++impactRequest;
  const params = new URLSearchParams({library:$("library").value, old:$("old").value, new:$("new").value});
  $("report").replaceChildren(el("p", "empty", t("loading")));
  try {
    const result = await request("/api/impact?" + params);
    if (ticket === impactRequest) { report = result; renderImpact(); }
  } catch { error(); }
}
function renderDoctor() {
  if (!checks) return;
  $("doctor").replaceChildren(el("div", "card checks", ...checks.map(c =>
    line(t(c.check), c.detail + (c.hint ? " · " + t("hint_" + c.check) : ""), badge(c.status), c.caller ? () => showGraph(c.caller) :
      c.check === "missing_library" || c.check === "missing_translation" ? () => {
        $("kind").value = "catalog"; updateKind(); openTab("sources");
      } : null))));
}
function translate() {
  $("globe").title = t("language") + " · " + lang.toUpperCase();
  $("globe").setAttribute("aria-label", $("globe").title);
  for (const b of $("languages").children) b.setAttribute("aria-pressed", b.dataset.language === lang);
  $("stop").hidden = !data.stop_token;
  document.documentElement.lang = lang;
  for (const b of tabs) b.textContent = t(b.dataset.tab);
  for (const node of document.querySelectorAll("[data-copy]")) node.textContent = t(node.dataset.copy);
  $("project").textContent = (data.demo ? t("demo") : data.root) + " · v" + data.version;
  $("counts").replaceChildren(stat(data.local, "local"), stat(data.tests, "tests"),
    stat(data.libraries.length, "libraries"));
  $("projects").setAttribute("aria-label", t("projectImport"));
  $("projects").replaceChildren(...data.projects.map(p => option(p.id,p.demo ? t("demo") : p.label)));
  $("projects").value = data.project;
  $("projects").hidden = data.projects.length < 2;
  $("focus").placeholder = t("focusHint");
  closePicker();
  sourceFields();
  if (preview) renderPreview();
  else resetPreview();
  $("query").placeholder = t("query");
  $("query").setAttribute("aria-label", t("query"));
  $("type").setAttribute("aria-label", t("type"));
  $("scope").setAttribute("aria-label", t("library"));
  const library = $("scope").value;
  $("scope").replaceChildren(option("", t("allLibraries")), ...data.libraries.map(name => option(name,name)));
  $("scope").value = data.libraries.includes(library) ? library : "";
  const type = $("type").value || "all";
  $("type").replaceChildren(...["all","local","testcase","library"].map(k => option(k, t(k))));
  $("type").value = type;
  $("scope").disabled = type === "testcase" || !data.libraries.length;
  $("features").replaceChildren(paged(data.scenarios, s => el("article", "feature card",
    el("h2", "", s.name), el("span", "sub", s.feature + " · " + path(s)),
    el("p", "code", s.steps.join("\n")))));
  if (!data.scenarios.length) $("features").append(el("p", "empty", t("noFeatures")));
  if (report) renderImpact();
  if ($("library").disabled) $("report").replaceChildren(el("p", "empty", t("noVersions")));
  renderDoctor();
  openTab(active, false);
  searchPage(pageOffset, selected);
}
let projectRequest = 0;
async function changeProject(project, tab, imported) {
  const ticket = ++projectRequest;
  const next = await request("/api/workspace?compact=true&project=" + project);
  if (ticket !== projectRequest) return;
  data = next;
  checks = null;
  historyNodes = [];
  ++diagramRequest;
  selected = null;
  resetFilters();
  active = tab;
  setupProject();
  if (imported) {
    const n = data.nodes.find(n => n.kind === "library" && n.parent === imported.name &&
      n.version === imported.version);
    if (n) {
      $("library").value = imported.name;
      versions();
      navigate(n.id);
    }
  }
}
async function init() {
  [data, messages] = await Promise.all([request("/api/workspace?compact=true"), request("/assets/messages.json")]);
  lang = data.language;
  bindHeader();
  tabs.forEach(b => b.onclick = () => openTab(b.dataset.tab));
  bindDirectory();
  $("versions").onsubmit = compare;
  bindGraph();
  bindSources();
  setupProject();
}
function setupProject() {
  const names = [...new Set(data.catalogs.map(c => c.name))];
  $("library").replaceChildren(...names.map(name => option(name, name)));
  $("library").disabled = !names.length;
  $("library").onchange = () => {
    versions();
    if (active === "compare" && !$("versions").querySelector("button").disabled) compare();
  };
  $("old").onchange = $("new").onchange = () => {
    $("versions").querySelector("button").disabled = $("old").value === $("new").value;
    report = null;
    $("report").replaceChildren();
    ++impactRequest;
  };
  versions();
  pageOffset = 0;
  byId = new Map(data.nodes.map(n => [n.id, n]));
  ++contextRequest;
  selected = data.nodes[0]?.id;
  translate();
}
async function renderStats() {
  const panel = $("stats"), project = data;
  panel.replaceChildren(el("p","sub",t("loading")));
  try {
    const s = await request("/api/stats");
    if (data !== project || active !== "stats") return;
    const metric = (label, value) => el("div", "card metric", el("span","sub",t(label)),
      el("strong","",value));
    const metrics = el("div","metrics", ...[
      ["tests",s.tests], ["local",s.local_keywords], ["catalogKeywords",s.catalog_keywords],
      ["snapshots",s.snapshots], ["translations",s.translations], ["features",s.scenarios]
    ].map(([label, count]) => metric(label,count)));
    const pct = s.sites ? Math.round(100*s.resolved/s.sites) + "%" : "—";
    const calls = el("article","card fields",el("div","title",el("h3","",t("sites")),
      el("strong","",s.resolved + " / " + s.sites + " · " + pct)));
    const meter = el("meter");
    meter.max = s.sites || 1;
    meter.value = s.resolved;
    meter.setAttribute("aria-label",t("resolved"));
    calls.append(meter, el("div","chips",stat(s.distinct_links,"links"),stat(s.suites,"suites"),
      stat(s.resources,"resources"),stat(s.python_libraries,"python")));
    for (const k of ["resolved","unresolved","ambiguous","dynamic","imports_pending"]) {
      const label = k === "imports_pending" ? "importsPending" : k;
      const value = s[k];
      const click = !value ? null : k === "imports_pending" ? () => openTab("doctor") :
        () => {
          showSites(k);
        };
      calls.append(line(t(label), "", badge(k, value), click));
    }
    const list = el("div","scroll");
    list.id = "siteList";
    calls.append(list);
    const top = el("article","card fields",el("h3","",t("top")));
    for (const item of s.top) {
      const n = definition(item.id);
      top.append(graphRow(n,n.version ? n.parent + " · " + n.version : path(n),item.calls));
    }
    if (!s.top.length) top.append(el("p","sub",t("empty")));
    const libraries = el("article","card fields",el("h3","",t("libraries")));
    for (const lib of s.libraries) {
      const row = el("details");
      row.append(el("summary","",lib.name + " · " + lib.version, badge("library",lib.used + " / " + lib.keywords),
        stat(lib.calls,"calls")));
      row.ontoggle = () => {
        if (row.open && row.children.length === 1) {
          row.append(paged(lib.definitions, id => graphRow(definition(id),lib.name + " · " + lib.version)));
        }
      };
      libraries.append(row);
    }
    if (!s.libraries.length) libraries.append(action("catalogImport", () => {
      $("kind").value = "catalog"; updateKind(); openTab("sources");
    }));
    const unused = el("article","card fields",el("h3","",t("unreferenced") + " · " + s.unreferenced.length),
      el("p","sub",t("unreferencedHint")));
    unused.append(paged(s.unreferenced, id => graphRow(definition(id), path(definition(id)))));
    panel.replaceChildren(metrics, el("div","statsGrid",calls,top,libraries,unused));
  } catch { error(); }
}
function bindHeader() {
  const globe = $("globe"), languages = $("languages");
  function toggle(open) {
    languages.hidden = !open;
    globe.setAttribute("aria-expanded", open);
    if (open) languages.querySelector("[aria-pressed=true]")?.focus();
  }
  globe.onclick = () => toggle(languages.hidden);
  for (const b of languages.children) b.onclick = () => {
    toggle(false);
    globe.focus();
    lang = b.dataset.language;
    translate();
  };
  document.addEventListener("pointerdown", e => {
    if (!e.target.closest(".locale")) toggle(false);
  });
  document.addEventListener("focusin", e => {
    if (!e.target.closest(".locale")) toggle(false);
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !languages.hidden) {
      toggle(false);
      globe.focus();
    }
  });
  const dialog = $("shutdown"), confirm = $("confirmStop");
  $("stop").onclick = () => {
    if (busy) return;
    $("stopError").textContent = "";
    dialog.showModal();
    $("cancelStop").focus();
  };
  $("cancelStop").onclick = () => dialog.close();
  dialog.oncancel = e => { if (confirm.disabled) e.preventDefault(); };
  confirm.onclick = async () => {
    confirm.disabled = $("cancelStop").disabled = true;
    try {
      const response = await fetch("/api/stop", {
        method:"POST", headers:{"Content-Type":"application/json","X-RF-RAG":"1",
          "X-RF-RAG-Session":data.stop_token}, body:"{}"
      });
      if (response.status !== 204) {
        $("stopError").textContent = t(response.status === 409 ? "stopBusy" : "stopError");
        return;
      }
      dialog.close();
      document.querySelector("header").hidden = document.querySelector("main").hidden = true;
      $("stopped").hidden = false;
      $("stopped").focus();
    } catch { $("stopError").textContent = t("stopError"); }
    finally { confirm.disabled = $("cancelStop").disabled = false; }
  };
}

let siteTicket = 0;
async function showSites(status, offset = 0) {
  const ticket = ++siteTicket, panel = $("siteList");
  try {
    const result = await request("/api/sites?" + new URLSearchParams({status, offset, limit:pageSize}));
    if (ticket !== siteTicket || !panel.isConnected) return;
    panel.replaceChildren(pager(result.total, offset, next => showSites(status, next)));
    for (const edge of result.items) panel.append(line(edge.name, path(definition(edge.caller), edge.line),
      badge(status), () => showGraph(edge.caller)));
  } catch { if (ticket === siteTicket && panel.isConnected) error(); }
}

init().catch(error);
