"use strict";
let preview, previewTicket = 0, busy = false;
function sourceFields() {
  const local = $("source").value === "local";
  const catalog = $("kind").value === "catalog";
  const repo = !local && $("source").value !== "url";
  $("localFiles").hidden = !local;
  $("folderLabel").hidden = catalog || !("webkitdirectory" in $("folder"));
  $("remote").hidden = local;
  $("repository").hidden = !repo;
  $("catalogFields").hidden = !catalog;
  $("filePathField").hidden = !repo || !catalog;
  $("filePath").required = repo && catalog;
  $("url").required = !local;
  const defaultBranch = $("refType").value === "branch";
  $("ref").required = repo && !defaultBranch;
  $("ref").placeholder = defaultBranch ? t("defaultBranch") : "";
  $("files").multiple = !catalog;
  $("files").accept = catalog ? ".json,.xml,.libspec" : ".robot,.resource,.py,.feature,.zip,.libspec,.xml,.json,.toml,.lock,.txt";
  $("url").placeholder = repo ? "https://" + $("source").value + ".com/owner/repository" :
    catalog ? "https://example.org/libdoc.json" : "https://example.org/project.zip";
  $("sourceHelp").textContent = t(catalog ? (repo ? "repoCatalogHelp" : "catalogHelp") :
    repo ? "repoHelp" : "projectHelp");
}
function resetPreview() {
  ++previewTicket;
  preview = null;
  $("previewPanel").replaceChildren(el("h3", "", t("preview")), el("p", "sub", t("previewHelp")));
}
function updateKind() {
  $("files").value = $("folder").value = "";
  sourceFields();
  resetPreview();
}
function addBundle() {
  const row = el("div", "bundle");
  const field = (label, type, cls) => {
    const input = el("input", cls);
    input.type = type;
    input.required = true;
    if (type === "file") input.accept = ".json";
    return el("label", "", el("span", "", t(label)), input);
  };
  row.append(field("language", "text", "localeCode"), field("version", "text", "bundleVersion"),
    field("translationFile", "file", "translationFile"),
    action("remove", () => { row.remove(); $("addBundle").disabled = false; resetPreview(); }));
  $("bundles").append(row);
  $("addBundle").disabled = $("bundles").children.length >= 12;
  resetPreview();
}
function readFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = reject;
    reader.onload = () => resolve({name:file.webkitRelativePath || file.name,
      data:reader.result.split(",")[1]});
    reader.readAsDataURL(file);
  });
}
async function collect() {
  const source = $("source").value, kind = $("kind").value;
  const body = {source, kind};
  const items = source === "local" ? [...$("files").files] : [];
  if (source === "local" && !items.length && kind === "project") {
    items.push(...[...$("folder").files].filter(f =>
      (/\.(robot|resource|py|feature|libspec|xml|json)$/i.test(f.name) ||
       /^(uv.lock|poetry.lock|Pipfile.lock|requirements.lock|requirements.txt|constraints.txt|pyproject.toml|robot.toml)$/.test(f.name)) &&
      !/(^|\/)(\.git|\.venv|venv|\.idea|__pycache__|node_modules)\//.test(f.webkitRelativePath)));
  }
  if (source === "local" && !items.length) throw Error(t("chooseFiles"));
  const extra = kind === "catalog" ? [...$("bundles").children] : [];
  if (items.length > 2000 || extra.length > 12 ||
      [...items, ...extra.map(row => row.querySelector("input[type=file]").files[0])]
        .reduce((n,f) => n + f.size, 0) > 16 * 1024 * 1024) throw Error(t("limit"));
  if (source === "local") body.files = await Promise.all(items.map(readFile));
  else body.url = $("url").value.trim();
  if (["github","gitlab"].includes(source)) {
    body.ref = $("ref").value.trim();
    body.ref_type = $("refType").value;
    if (kind === "catalog") body.file_path = $("filePath").value.trim();
  }
  if (kind === "catalog") {
    body.version = $("libVersion").value.trim();
    body.translations = await Promise.all(extra.map(async row => ({
      language:row.querySelector(".localeCode").value.trim(),
      version:row.querySelector(".bundleVersion").value.trim(),
      file:await readFile(row.querySelector("input[type=file]").files[0])
    })));
  }
  return body;
}
async function sendImport(action, body) {
  const response = await fetch("/api/import/" + action + "?project=" + data.project, {
    method:"POST", headers:{"Content-Type":"application/json","X-RF-RAG":"1",
      ...(body.generate ? {"X-RF-RAG-Session":data.stop_token} : {})},
    body:JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) {
    if (action === "preview" && result.code && messages[lang]?.[result.code]) {
      throw Error(t(result.code).replace("{ref}", () => result.ref));
    }
    throw Error(result.detail || t("failed"));
  }
  return result;
}
function disableImport(value) {
  busy = value;
  $("stop").disabled = busy;
  for (const item of document.querySelectorAll("#sources input,#sources button,#sources select,#projects")) {
    item.disabled = value;
  }

}
function renderPreview() {
  const panel = $("previewPanel"), {stats, catalog} = preview;
  panel.replaceChildren(el("h2", "", catalog ? catalog.name + " · " + catalog.version : preview.label));
  if (catalog) {
    panel.append(el("p", "sub", catalog.source), el("div","chips",stat(catalog.keywords,"keywords"),
      ...catalog.languages.map(lang => badge("translation",lang))));
  } else panel.append(el("div","chips",stat(stats.local_keywords,"local"),stat(stats.tests,"tests"),
    stat(stats.bdd_tests,"bddTests"),...(stats.scenarios ? [stat(stats.scenarios,"gherkin")] : []),
    stat(stats.resources,"resources"),stat(stats.python_libraries,"python")));
  panel.append(el("p","sub",t("projectResult")), el("div","chips",stat(stats.resolved,"resolved"),
    stat(stats.unresolved + stats.ambiguous + stats.dynamic,"pending"),stat(stats.imports_pending,"importsPending")));
  if (!catalog && preview.catalogs?.length) {
    panel.append(el("p", "sub", preview.catalogs.map(lib => lib.name + " " + lib.version).join(" · ")));
  }
  if (!preview.catalogs?.length && preview.dependencies?.length) {
    panel.append(el("p", "sub", preview.dependencies.map(lib => lib.name + " · " + t("lib_" + lib.status)).join(" / ")));
  }
  const persist = el("input");
  persist.type = "checkbox";
  if (preview.can_save) panel.append(el("label", "save", persist, t(preview.catalogs?.length ? "saveCatalog" : "saveProject")));
  const confirm = el("button","primary",t("confirm"));
  confirm.onclick = async () => {
    if (busy) return;
    disableImport(true);
    try {
      const result = await sendImport("confirm", {token:preview.token, persist:persist.checked});
      const destination = catalog ? "explore" : "catalogs";
      $("importForm").reset();
      $("bundles").replaceChildren();
      updateKind();
      await changeProject(result.project, destination, catalog);
    } catch (e) { $("notice").textContent = e.message; }
    finally { disableImport(false); }
  };
  panel.append(el("p", "sub", t("sessionOnly")), confirm);
}
async function previewSources(event) {
  event.preventDefault();
  if (busy) return;
  resetPreview();
  const ticket = previewTicket;
  $("notice").textContent = "";
  $("previewPanel").replaceChildren(el("p","sub",t("loading")));
  disableImport(true);
  try {
    const result = await sendImport("preview", await collect());
    if (ticket === previewTicket) { preview = result; renderPreview(); }
  } catch (e) {
    if (ticket === previewTicket) { resetPreview(); $("notice").textContent = e.message; }
  } finally { disableImport(false); }
}
async function addGuide(event) {
  event.preventDefault();
  if (busy) return;
  const file = $("guideFile").files[0];
  if (!file || file.size > 512 * 1024) { $("notice").textContent = t("guideHint"); return; }
  disableImport(true);
  try {
    const body = {name:file.name, text:await file.text(), source:$("guideSource").value.trim(),
                  rf_version:$("guideVersion").value.trim()};
    const result = await fetch("/api/guides", {method:"POST",
      headers:{"Content-Type":"application/json","X-RF-RAG":"1"}, body:JSON.stringify(body)});
    if (!result.ok) throw Error(t("guideHint"));
    const saved = await result.json();
    $("guideForm").reset();
    $("guidePanel").open = false;
    if (await changeProject("all", "explore")) {
      $("type").value = "guide";
      $("query").value = saved.name;
      $("type").onchange();
      $("notice").textContent = saved.name + " · " + saved.sections + " " + t("sections");
    }
  } catch { $("notice").textContent = t("guideHint"); }
  finally { disableImport(false); }
}

function bindSources() {
  $("guideForm").onsubmit = addGuide;
  $("kind").onchange = updateKind;
  $("source").onchange = () => { sourceFields(); resetPreview(); };
  $("refType").onchange = () => { sourceFields(); resetPreview(); };
  $("importForm").oninput = resetPreview;
  $("importForm").onsubmit = previewSources;
  $("addBundle").onclick = addBundle;
  $("files").onchange = () => { $("folder").value = ""; resetPreview(); };
  $("folder").onchange = () => { $("files").value = ""; resetPreview(); };
  $("projects").onchange = () => {
    const id = $("projects").value;
    changeProject(id, active).catch(error);
  };
  updateKind();
}
