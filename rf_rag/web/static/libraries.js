"use strict";

let libraryTicket = 0;
async function changeLibrary(body) {
  if (busy) return;
  if (["purge","forget"].includes(body.action)) {
    const prompt = body.action === "purge" ? t("purgeWarning") + " " + body.name + " " + body.version
                                           : t("forgetWarning");
    if (!window.confirm(prompt)) return;
    body.confirm = true;
  }
  disableImport(true);
  try {
    const result = await sendImport("libraries", body);
    await changeProject(result.project, "catalogs");
  } catch (e) { $("notice").textContent = e.message; }
  finally { disableImport(false); }
}

function addTranslation(lib, box) {
  const form = el("form", "chips");
  const input = (key, type, value) => {
    const field = el("input");
    field.type = type;
    field.required = true;
    field.value = value;
    field.setAttribute("aria-label", t(key));
    field.placeholder = t(key);
    if (type === "file") field.accept = ".json";
    form.append(field);
    return field;
  };
  const language = input("language","text",lang);
  const version = input("version","text","");
  const file = input("translationFile","file","");
  form.append(el("button","primary",t("confirm")));
  form.onsubmit = async event => {
    event.preventDefault();
    try {
      if (file.files[0].size > 16 * 1024 * 1024) throw Error(t("limit"));
      await changeLibrary({action:"translate",name:lib.name,version:lib.version,
        translation:{language:language.value, version:version.value, file:await readFile(file.files[0])}});
    } catch (e) { $("notice").textContent = e.message; }
  };
  box.replaceChildren(form);
}

function installation(info) {
  if (!info) return "";
  const title = t("env_" + info.installation) + (info.installed_version ? " · " + info.installed_version : "");
  const tag = badge(info.installation === "installed" ? "ok" :
                    info.installation === "unknown" ? "" : "review", title);
  tag.title = t("need_" + info.dependency_action);
  return tag;
}

function chooseLibrary(name, packageName, container, project, ticket, collector, core = []) {
  const isStandard = name === "standard";
  const chosen = new Set(core.map(item => item.name));
  const panel = el("div", "card fields acquisition");
  const heading = el("h3", "", name === "standard" ? t("rfStandard") : name || t("customLib"));
  const body = el("div", "chips");
  const note = el("p", "sub");
  note.setAttribute("role", "status");
  const close = action("cancelStop", () => container.replaceChildren());
  if (isStandard) panel.classList.add("rf-core");
  panel.append(el("div", "title", heading, isStandard ? "" : close), body, note);
  container.replaceChildren(panel);
  const current = () => panel.isConnected && ticket === libraryTicket && project === data.project;
  const input = (key, value = "") => {
    const field = el("input");
    field.value = value;
    field.placeholder = t(key);
    field.setAttribute("aria-label", t(key));
    field.autocomplete = "off";
    field.maxLength = 160;
    return field;
  };
  const importFile = () => { $("kind").value = "catalog"; updateKind(); openTab("sources"); };
  const lookup = async (online = true) => {
    if (!current() || (busy && online)) return;
    if (!name || !packageName) {
      note.textContent = t("customHelp");
      const library = input("libraryName",name), dist = input("distName",packageName);
      body.replaceChildren(library,dist,action("findVersions", () => {
        if (!library.value.trim() || !dist.value.trim()) return;
        name = library.value.trim();
        packageName = dist.value.trim();
        heading.textContent = name;
        lookup();
      }));
      return;
    }
    note.textContent = t("loading");
    body.replaceChildren();
    close.disabled = true;
    panel.querySelectorAll(".after-choice").forEach(node => node.remove());
    try {
      const result = await sendImport("versions", {name, package:packageName, online});
      if (!current()) return;
      collector = collector && result.can_generate;
      if (!isStandard) name = result.name;
      packageName = result.package;
      const options = el("select");
      options.setAttribute("aria-label", isStandard ? t("rfVersion") : t("version"));
      options.append(option("", t("chooseVersion")));
      for (const item of result.versions) {
        const markers = [item.cached && t("cached"), item.published && t("published"),
          item.installed && t("env_installed"), item.declared && t("declared")].filter(Boolean);
        if (isStandard && !item.cached && Object.keys(item.counts).length) markers.push(t("someCached"));
        if (!markers.length && online) markers.push(t("release"));
        options.append(option(item.version, [item.version, ...markers].join(" · ")));
      }
      options.value = result.preferred || "";
      if (options.selectedIndex === -1) options.value = "";
      const manual = input("version");
      manual.maxLength = 80;
      manual.hidden = true;
      options.append(option("manual",t("otherVersion")));
      const version = () => options.value === "manual" ? manual.value.trim() : options.value;
      const status = el("div", "fields fallback");
      const generateButton = el("button","",t("generateDocs"));
      const warning = el("p","sub");
      const rf = input("rfVersion", result.rf_version);
      const rfLabel = el("label","",t("rfVersion"),rf);
      generateButton.hidden = !collector;
      const local = () => version() === result.installed_version;
      status.hidden = true;
      const apply = el("button","primary",t("addDocumentation"));
      const selectedVersion = () => result.versions.find(v => v.version === version());
      const selection = () => [...chosen];
      const full = () => chosen.size === core.length;
      const cached = () => isStandard && chosen.size > 0 &&
        selection().every(n => Object.hasOwn(selectedVersion()?.counts || {}, n));
      const count = el("span","sub");
      const grid = el("div","core-grid");
      const boxes = core.map(item => {
        const checkbox = el("input");
        checkbox.type = "checkbox";
        checkbox.checked = chosen.has(item.name);
        const size = el("span","sub");
        checkbox.onchange = () => {
          if (checkbox.checked) chosen.add(item.name);
          else chosen.delete(item.name);
          refresh();
        };
        grid.append(el("label","",checkbox,item.name,size));
        return {name:item.name,checkbox,size};
      });
      const selectAll = checked => {
        chosen.clear();
        for (const box of boxes) {
          box.checkbox.checked = checked;
          if (checked) chosen.add(box.name);
        }
        refresh();
      };
      const add = async generate => {
        if (busy || !current() || !version() || (isStandard && !chosen.size)) return;
        const selected = version();
        const installed = local();
        disableImport(true);
        for (const control of panel.querySelectorAll("input,button,select")) control.disabled = true;
        status.hidden = true;
        note.textContent = t(generate ? "generating" : "loading");
        try {
          const outcome = await sendImport("acquire", {name, package:packageName, version:selected,
            ...(isStandard && !full() ? {libraries:selection()} : {}),
            generate, consent:generate ? packageName + "==" + selected : "",
            rf_version:generate && !installed && !isStandard ? rf.value.trim() : ""});
          if (!current()) return;
          if (outcome.status === "ready") {
            await changeProject(outcome.project,"catalogs");
            $("notice").textContent = (isStandard ? "Robot Framework" : name) + " " + selected + " · " +
              outcome.keywords + " " + t("keywords") +
              (outcome.libraries.some(lib => !lib.active) ? " · " + t("keptVersion") : "") +
              (outcome.libraries.some(lib => lib.origin === "static") ? " · " + t("staticHint") : "");
          } else {
            note.textContent = t("noExport");
            status.hidden = false;
            status.replaceChildren(action("catalogImport",importFile));
          }
        } catch (e) {
          if (current()) {
            note.textContent = e.message;
            status.hidden = false;
            status.replaceChildren(action("retryDoc",()=>add(false)),action("catalogImport",importFile));
          }
        }
        finally {
          disableImport(false);
          for (const control of panel.querySelectorAll("input,button,select")) control.disabled = false;
          updateButtons();
        }
      };
      apply.onclick = () => add(false);
      generateButton.onclick = () => add(true);
      const updateButtons = () => {
        apply.disabled = generateButton.disabled = !version() || (isStandard && !chosen.size);
        if (!isStandard) return;
        const counts = selectedVersion()?.counts || {};
        for (const box of boxes) box.size.textContent = counts[box.name] ?? "";
        const total = selection().reduce((sum, n) => sum + (counts[n] || 0), 0);
        count.textContent = chosen.size + " / " + core.length + " " + t("libraries") +
          (cached() ? " · " + total + " " + t("keywords") : "");
        apply.textContent = t(full() ? "addCore" : "addSelected");
        generateButton.hidden = !collector || cached() || !chosen.size || !version();
        // Keep one obvious action for an RF release without a local catalog.
        apply.hidden = !generateButton.hidden;
        generateButton.classList.toggle("primary", !generateButton.hidden);
      };
      const refresh = () => {
        manual.hidden = options.value !== "manual";
        updateButtons();
        rfLabel.hidden = !collector || isStandard || local() || !version();
        warning.hidden = generateButton.hidden || !version();
        warning.textContent = t("trustWarning") + " " + packageName + "==" + version() + " · " +
          (local() ? t("fromTarget") : t("fromTemporary"));
        status.hidden = true;
        note.textContent = isStandard && !result.offline ?
          (!chosen.size ? t("selectCore") : cached() ? t("coreLocal") : t("coreMissing")) :
          packageName + " · " + t(result.offline ? "offlineVersions" : "versionHelp");
      };
      options.onchange = manual.oninput = refresh;
      body.replaceChildren(options,manual);
      if (!online || result.offline) body.append(action(isStandard ? "moreVersions" : "findVersions",()=>lookup(true)));
      if (isStandard) {
        const toolbar = el("div","chips",action("selectAll",()=>selectAll(true)),
            action("selectNone",()=>selectAll(false)),count);
        const buttons = el("div","chips",apply,generateButton);
        panel.insertBefore(el("div","fields core-selection after-choice",toolbar,grid,buttons),note);
      } else body.append(apply,generateButton);
      for (const node of [rfLabel,warning,status]) node.classList.add("after-choice");
      panel.append(rfLabel,warning,status);
      refresh();
    } catch (e) {
      if (current()) {
        note.textContent = e.message;
        body.replaceChildren(action("retryDoc",()=>lookup(online)));
      }
    }
    finally { close.disabled = false; }
  };
  lookup(name !== "standard");
}

async function marketDirectory(container, pick, known, info) {
  const panel = el("div", "card fields");
  container.replaceChildren(panel);
  const close = action("cancelStop", () => container.replaceChildren());
  panel.append(el("div","title",el("h3","","MarketSquare"),close), el("p","sub",t("loading")));
  try {
    let rows, offline = false;
    try {
      rows = await sendImport("marketsquare", {});
    } catch (e) {
      // The shipped registry is usable even when GitHub is rate-limited.
      offline = true;
      const repos = new Map();
      for (const item of Object.values(info.profiles).flat()) {
        if (!item.repository?.toLowerCase().startsWith("marketsquare/")) continue;
        const name = item.repository.split("/")[1];
        if (!repos.has(name)) repos.set(name, {name,libraries:[]});
        repos.get(name).libraries.push(item.name);
      }
      rows = [...repos.values()];
    }
    if (!panel.isConnected) return;
    const search = el("input");
    search.type = "search";
    search.placeholder = t("findLibrary");
    search.setAttribute("aria-label",t("findLibrary"));
    const list = el("div","market-list");
    const note = el("p","sub",t(offline ? "marketOffline" : "marketHint"));
    note.setAttribute("role","status");
    let other = false;
    const toggle = action("otherProjects", () => {
      other = !other;
      toggle.textContent = t(other ? "onlyLibraries" : "otherProjects");
      note.textContent = t(other ? "marketOtherHint" : "marketHint");
      render();
    });
    toggle.hidden = offline;
    const quick = async name => {
      if (busy || !panel.isConnected) return;
      disableImport(true);
      for (const button of panel.querySelectorAll("button")) button.disabled = true;
      note.textContent = name + " · " + t("loading");
      try {
        const result = await sendImport("acquire", {name,package:known.get(name),latest:true});
        if (!panel.isConnected) return;
        if (result.status !== "ready") {
          note.textContent = name + " " + result.version + " · " + t("noExport") + " " + t("pickVersion");
          return;
        }
        await changeProject(result.project,"catalogs");
        $("notice").textContent = name + " " + result.libraries[0].version + " · " + result.keywords +
          " " + t("keywords") + (result.libraries[0].active ? "" : " · " + t("keptVersion")) +
          (result.libraries[0].origin === "static" ? " · " + t("staticHint") : "");
      } catch (e) { if (panel.isConnected) note.textContent = e.message; }
      finally {
        disableImport(false);
        for (const button of panel.querySelectorAll("button")) button.disabled = false;
      }
    };
    const render = () => {
      const term = search.value.trim().toLowerCase();
      list.replaceChildren();
      for (const row of rows) {
        if (other ? row.libraries.length : !row.libraries.length) continue;
        if (![row.name,...row.libraries].join(" ").toLowerCase().includes(term)) continue;
        const link = el("a","",row.name);
        link.href = "https://github.com/MarketSquare/" + encodeURIComponent(row.name);
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        const entry = el("div","market-entry",
          el("div","chips",link,row.archived ? badge("review",t("archivedProject")) : ""));
        for (const name of row.libraries) {
          const chosen = info.active.find(lib => lib.name === name);
          const title = el("strong","",name + (chosen ? " · " + chosen.version : ""));
          const add = action("importNow",()=>quick(name));
          add.setAttribute("aria-label",t("importNow") + " " + name);
          const select = action("pickVersion",()=>pick(name,known.get(name)));
          select.setAttribute("aria-label",t("pickVersion") + " · " + name);
          entry.append(el("div","chips",title,add,select));
        }
        list.append(entry);
      }
      if (!list.children.length) list.append(el("p","sub",t("noResults")));
    };
    search.oninput = render;
    panel.lastChild.replaceWith(el("div","chips market-tools",search,toggle), note, list);
    render();
  } catch (e) { if (panel.isConnected) panel.lastChild.textContent = e.message; }
}

function compareVersions(name, old, next) {
  $("library").value = name;
  versions();
  $("old").value = old;
  $("new").value = next;
  openTab("compare");
}

async function libraryPanel() {
  const ticket = ++libraryTicket;
  const panel = $("catalogs");
  panel.replaceChildren(el("p","sub",t("loading")));
  try {
    const info = await request("/api/libraries");
    if (ticket !== libraryTicket) return;
    if (data.project === "all") {
      const inventory = el("article", "card fields", projectChoice());
      inventory.append(paged(info.available, lib => line(lib.name + " · " + lib.version,
        [lib.package, lib.source].filter(Boolean).join(" · "),
        badge(lib.active ? "library" : "review", lib.keywords + " · " +
          (lib.active ? lib.projects.length + " " + t("projectsLabel") : t("storedOnly"))),
        () => browseLibrary(lib))));
      if (!info.available.length) inventory.append(el("p", "empty", t("empty")));
      panel.replaceChildren(inventory);
      return;
    }
    const toolbar = el("div", "chips");
    if (!info.readonly) {
      const byGroup = el("select");
      const picker = el("div", "library-picker");
      byGroup.setAttribute("aria-label",t("library"));
      const core = el("div","core-picker");
      const standard = info.profiles.standard.filter(item => item.name !== "Remote");
      const filter = el("input");
      filter.type = "search";
      filter.placeholder = t("findLibrary");
      filter.setAttribute("aria-label",t("findLibrary"));
      const known = new Map();
      byGroup.append(option("", t("chooseThirdParty")));
      byGroup.firstChild.disabled = true;
      for (const [id, items] of Object.entries(info.profiles)) {
        if (id === "standard") continue;
        const group = el("optgroup");
        group.label = id;
        for (const item of items) {
          known.set(item.name,item.package);
          const entry = option(item.name,item.name);
          entry.dataset.search = [item.name, item.package, id, item.repository || ""].join(" ").toLowerCase();
          group.append(entry);
        }
        byGroup.append(group);
      }
      byGroup.append(option("custom",t("customLib")));
      const pick = (name, pkg) => chooseLibrary(name, pkg, picker, data.project, ticket, info.collector);
      const open = action("pickVersion",()=>pick(byGroup.value === "custom" ? "" : byGroup.value,
        known.get(byGroup.value)));
      byGroup.onchange = () => { picker.replaceChildren(); open.disabled = !byGroup.value; };
      open.disabled = true;
      filter.oninput = () => {
        const query = filter.value.trim().toLowerCase();
        let first = null;
        for (const group of byGroup.querySelectorAll("optgroup")) {
          for (const entry of group.children) {
            entry.hidden = !entry.dataset.search.includes(query);
            if (!entry.hidden && !first) first = entry;
          }
          group.hidden = [...group.children].every(entry => entry.hidden);
        }
        byGroup.value = query ? (first?.value || "custom") : "";
        byGroup.onchange();
      };
      filter.onkeydown = event => {
        if (event.key === "Enter") { event.preventDefault(); open.click(); }
      };
      toolbar.append(filter,byGroup,open,
        action("marketDirectory",() => marketDirectory(picker,pick,known,info)));
      panel.replaceChildren(core,el("h3","external-title",t("thirdParty")),toolbar,picker);
      chooseLibrary("standard", "robotframework", core, data.project, ticket, info.collector, standard);
      if (!info.base) toolbar.append(action("forgetProject", () => changeLibrary({action:"forget"})));
    }
    toolbar.append(action("catalogImport", () => { $("kind").value = "catalog"; updateKind(); openTab("sources"); }));
    if (info.readonly) panel.replaceChildren(toolbar);
    else panel.append(el("p","sub",info.target ? t("targetEnv")+" · "+info.target : t("noTarget")));
    const rows = new Map(info.dependencies.map(dep => [dep.name.toLowerCase(), dep]));
    for (const lib of [...info.versions, ...info.available]) {
      const key = lib.name.toLowerCase();
      if (!rows.has(key)) rows.set(key, {name:lib.name,sites:[],status:"available",available:[]});
      const row = rows.get(key);
      if (!row.available?.includes(lib.version)) (row.available ||= []).push(lib.version);
    }
    if (!rows.size) panel.append(el("p","sub",t("noLibraries")));
    for (const dep of rows.values()) {
      const key = dep.name.toLowerCase();
      const lib = info.active.find(c => c.name.toLowerCase() === key &&
        (!dep.version || c.version === dep.version));
      const status = lib && dep.status === "available" ? "ready" : dep.status;
      const title = dep.name + (!lib && dep.version ? " · " + dep.version : "");
      const detail = [dep.package, ...dep.sites.map(s => s.source + ":" + s.line)].filter(Boolean).join(" · ");
      const box = el("article", "card library-card",
        el("div","chips",el("strong","",title),lib ? "" : badge("library",t("lib_" + status))),
        el("p","sub",detail));
      if (dep.availability) {
        box.append(el("div","chips",installation(dep.availability),
          el("span","sub",t("need_" + dep.availability.dependency_action))));
      }
      const actions = el("div","chips");
      const cmd = (name,version) => changeLibrary({action:name, name:dep.name, version:version || ""});
      if (dep.override) box.append(el("p","sub",t("declaredVersion") + " " + dep.declared.join(", ")));
      if (!info.readonly && !["dynamic","remote","local"].includes(status)) {
        if (status === "hidden") actions.append(action("showLib", () => cmd("show")));
        const releases = info.versions.filter(c => c.name.toLowerCase() === key);
        const order = [...(dep.available || [])].sort((a,b) => Number(b === lib?.version) - Number(a === lib?.version));
        for (const v of order) {
          const release = releases.find(c => c.version === v);
          const stored = info.available.find(c => c.name.toLowerCase() === key && c.version === v);
          const current = lib?.version === v;
          const row = el("div","chips lib-release",el("strong","",v),
            badge(current ? "library" : "review",t(current ? "lib_ready" : "lib_available")));
          const doc = release || stored;
          if (doc) {
            row.append(stat(doc.keywords,"keywords"));
            if (doc.origin === "static") row.append(badge("review",t("staticHint")));
            for (const lang of doc.languages || []) row.append(badge("translation",lang));
          }
          if (release) row.append(action("explore", () => browseLibrary(release)));
          if (current) {
            row.append(action("addBundle", () => addTranslation(lib, row)));
          } else {
            row.append(action("activateLib", () => cmd("add",v)));
            if (release && lib) row.append(action("compare", () => compareVersions(lib.name,lib.version,v)));
          }
          if ((info.persisted || info.base) && stored) row.append(action("purgeLib", () => cmd("purge",v)));
          box.append(row);
        }
        if (lib) actions.append(action("hideLib", () => cmd("hide")), action("removeLib", () => cmd("remove")));
        if (status !== "hidden" && !dep.available?.length && !dep.sites.length) {
          actions.append(action("removeLib", () => cmd("remove")));
        }
        if (status !== "hidden") {
          const nested = el("div","library-picker");
          actions.append(action("pickVersion", () => chooseLibrary(dep.name, dep.package || lib?.package,
            nested, data.project, ticket, info.collector)));
          box.append(actions,nested);
        }
      }
      if (!actions.parentNode) box.append(actions);
      panel.append(box);
    }
  } catch (e) { if (ticket === libraryTicket) error(); }
}
