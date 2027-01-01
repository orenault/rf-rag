"""A scoped static graph. An unresolved call is evidence, not a guessed edge."""
from collections import defaultdict, deque
from functools import cached_property
from hashlib import sha256
import json
from os.path import abspath
from pathlib import Path
import re

from rf_rag.analysis.catalog import Catalog, changes, select
from rf_rag.analysis.features import bdd_tests
from rf_rag.analysis.migration import findings
from rf_rag.core.keyword_names import keyword_key
from rf_rag.index.metadata_builder import build_workspace_metadata
from rf_rag.parser.keyword_body import Call, Import
from rf_rag.parser.locales import bdd_candidates


def _id(*parts):
    return sha256(json.dumps(parts).encode()).hexdigest()[:24]


def catalog_id(lib, key):
    return _id("catalog", lib.name.casefold(), lib.version, key)


def library_node(lib, kw, ident):
    return dict(id=ident, name=kw.name, kind="library", parent=lib.name, source=lib.source,
                line=None, version=lib.version, origin=lib.origin, key=kw.key, documentation=kw.doc,
                arguments=list(kw.args), translations=[t.model_dump() for t in kw.translations],
                deprecated=kw.deprecated)


def _library(imp):
    alias, lang = "", ""
    for i, arg in enumerate(imp.args):
        if arg.upper() in ("AS", "WITH NAME") and i + 1 < len(imp.args):
            alias = imp.args[i+1]
        if arg.lower().startswith("language="):
            lang = arg.split("=", 1)[1].lower().replace("_", "-")
    return alias or imp.name, lang


def _path(owner, name, root):
    name = name.replace("${CURDIR}", str(owner.parent)).replace("${/}", "/").replace("\\", "/")
    if re.search(r"[$@&%]\{", name):
        return None
    # Reject foreign paths before resolving anything, including Windows UNC shares.
    if name.startswith("//") or re.match(r"^[A-Za-z]:(?!/)", name):
        return None
    candidate = Path(abspath(owner.parent / name))
    if not candidate.is_relative_to(root):
        return None
    path = candidate.resolve()
    return path if path.is_relative_to(root) else None


class Graph:
    def __init__(self, meta, catalogs: list[Catalog], versions=None):
        self.root = meta.root
        self.metadata = meta
        self.catalogs = catalogs
        self.comparison = catalogs
        # Read-only versions are never part of the call resolver or the usage index.
        self.history = []
        self.archived = {}
        self.scenarios = []
        self.guides = {}
        self.nodes = {}
        # Containment is independent of calls: a suite does not execute a keyword.
        self.suites = {}
        self.suite_ids = {}
        self.members = defaultdict(list)
        self.parents = {}
        for suite in meta.robot_suites:
            source = suite.path.relative_to(self.root).as_posix()
            ident = _id("suite", source)
            self.suite_ids[source] = ident
            self.suites[ident] = dict(id=ident, name=suite.name, kind="suite", parent="",
                                      source=source, version=None, line=None, arguments=[],
                                      translations=[], documentation="", deprecated=False)
        self.dependencies = []
        self._occurrences = defaultdict(int)
        self.steps = {}
        self.edges = defaultdict(list)
        self.reverse = defaultdict(list)
        self.issues = []
        self.files = {f.path: f for f in (*meta.robot_suites, *meta.resource_files)}
        # RF activates the declared BDD vocabulary across the run, including
        # imported resource bodies. Keep the union within this project.
        languages = tuple(dict.fromkeys(code for f in self.files.values() for code in f.languages))
        self.languages = {
            path: tuple(dict.fromkeys((*source.languages, *languages)))
            for path, source in self.files.items()
        }
        self.locals = defaultdict(lambda: defaultdict(list))
        self.versions = {k.casefold(): v for k, v in (versions or {}).items()}
        self.libraries = defaultdict(list)
        self.lookups = {}
        self.scopes = {}
        for kw in meta.keywords:
            self._local(kw, kw.kind, kw.parent)
        for tc in meta.tests:
            self._local(tc, "testcase", tc.suite)
        for lib in catalogs:
            self.libraries[lib.name.casefold()].append(lib)
            for kw in lib.keywords:
                ident = catalog_id(lib, kw.key)
                self.nodes[ident] = library_node(lib, kw, ident)
        for path in self.files:
            self._scope(path)
        for ident, (path, steps) in self.steps.items():
            for step in steps:
                self._connect(ident, path, step)

    def _local(self, item, kind, parent):
        source = item.source.relative_to(self.root).as_posix()
        key = (kind, source, parent, keyword_key(item.name))
        self._occurrences[key] += 1
        ident = _id(*key, self._occurrences[key])
        self.nodes[ident] = dict(
            id=ident, name=item.name, kind=kind, parent=parent, source=source,
            line=item.lineno, version=None, key=keyword_key(item.name),
            documentation=item.documentation or "", arguments=item.arguments,
            translations=[], deprecated=False,
        )
        self.steps[ident] = (item.source, item.steps or [
            Call(name, item.lineno or 0) for name in getattr(item, "calls", [])
        ])
        if kind == "testcase":
            suite = self.suite_ids.get(source)
            if suite:
                self.members[suite].append(ident)
                self.parents[ident] = suite
        else:
            self.locals[item.source][keyword_key(item.name)].append(ident)

    def _scope(self, path):
        resources = []
        imports = []
        todo = deque([path])
        seen = set()
        while todo:
            current = todo.popleft()
            if current in seen:
                continue
            seen.add(current)
            for imp in self.files[current].imports:
                if imp.kind == "resource":
                    target = _path(current, imp.name, self.root)
                    if target in self.files:
                        todo.append(target)
                    else:
                        self._issue(current, imp, "missing_resource")
                else:
                    imports.append((current, imp))
            if current != path:
                resources.append(current)
        if "builtin" in self.libraries and not any(i.name.casefold() == "builtin" for _, i in imports):
            imports.append((path, Import("library", "BuiltIn", 0, ())))
        bindings = []
        for owner, imp in imports:
            alias, lang = _library(imp)
            from .profiles import canonical
            library = canonical(imp.name)
            if alias == imp.name:
                alias = library
            candidates = self.libraries.get(library.casefold(), [])
            if not candidates:
                target = _path(owner, imp.name, self.root)
                if target not in self.locals and "." not in imp.name:
                    target = _path(owner, imp.name + ".py", self.root)
                if target not in self.locals:
                    self._issue(owner, imp, "missing_library")
                    continue
                if alias == imp.name:
                    alias = target.stem
                bindings.append((alias, self.locals[target]))
                continue
            pin = self.versions.get(library.casefold())
            active = [lib for lib in candidates if not pin or lib.version == pin]
            if len(active) != 1:
                self._issue(owner, imp, "version_required" if active else "missing_version")
                continue
            lib = active[0]
            key = lib.name.casefold(), lib.version, lang
            if key not in self.lookups:
                mapping = defaultdict(list)
                for kw in lib.keywords:
                    ident = catalog_id(lib, kw.key)
                    mapping[keyword_key(kw.label(lang))].append(ident)
                self.lookups[key] = mapping
            if lang and not any(t.language == lang for kw in lib.keywords for t in kw.translations):
                self._issue(owner, imp, "missing_translation")
                continue
            bindings.append((alias, self.lookups[key]))
        self.scopes[path] = resources, bindings

    def _issue(self, owner, imp, reason):
        issue = dict(source=owner.relative_to(self.root).as_posix(), line=imp.line,
                     name=imp.name, status=reason)
        if issue not in self.issues:
            self.issues.append(issue)

    def _resolve(self, path, name):
        candidates = bdd_candidates(name, self.languages.get(path, ("en",)))
        detected = None
        dynamic = re.search(r"[$@&%]\{", name)
        for prefix, phase, code, stripped in candidates:
            info = dict(prefix=prefix, phase=phase, language=code)
            if dynamic:
                return "dynamic", [], info
            if detected is None:
                detected = info
            via, matches = self._resolve_exact(path, stripped)
            if matches:
                return via, matches, info
        if dynamic:
            return "dynamic", [], None
        via, matches = self._resolve_exact(path, name)
        # A literal keyword is a valid fallback. Preserve recognizable BDD
        # syntax even when the target is missing from the catalog.
        return via, matches, None if matches else detected

    def _resolve_exact(self, path, name):
        resources, bindings = self.scopes.get(path, ([], []))
        key = keyword_key(name)
        local = self.locals[path].get(key, [])
        if local:
            return "local", local
        qualified = []
        for alias, index in [(p.stem, self.locals[p]) for p in resources] + bindings:
            if name.casefold().startswith(alias.casefold() + "."):
                qualified.extend(index.get(keyword_key(name[len(alias)+1:]), []))
        if qualified:
            return "qualified", qualified
        targets = [k for p in resources for k in self.locals[p].get(key, [])]
        if targets:
            return "resource", targets
        return "library", [k for _, index in bindings for k in index.get(key, [])]

    def _connect(self, caller, path, step):
        via, matches, prefixed = self._resolve(path, step.name)
        matches = list(dict.fromkeys(matches))
        status = "resolved" if len(matches) == 1 else "ambiguous" if matches else (
            "dynamic" if via == "dynamic" else "unresolved")
        edge = dict(caller=caller, name=step.name, line=step.line, role=step.role,
                    target=matches[0] if status == "resolved" else None,
                    status=status, candidates=matches if status == "ambiguous" else [],
                    via=via, arity=len(step.args))
        if prefixed and step.role == "call":
            edge.update(bdd=True, **prefixed)
        self.edges[caller].append(edge)
        if edge["target"]:
            self.reverse[edge["target"]].append(edge)

    def include_history(self):
        """Expose other versions of selected libraries, without changing any call target."""
        seen = {(c.name.casefold(), c.version) for c in self.catalogs}
        for lib in self.comparison:
            name = lib.name.casefold()
            key = name, lib.version
            if name not in self.versions or key in seen:
                continue
            seen.add(key)
            self.history.append(lib)
            for kw in lib.keywords:
                ident = catalog_id(lib, kw.key)
                self.archived[ident] = dict(library_node(lib, kw, ident), active=False)

    @property
    def catalog_versions(self):
        return [*self.catalogs, *self.history]

    def definition(self, ident):
        return (self.nodes.get(ident) or self.archived.get(ident)
                or self.suites.get(ident) or self.guides.get(ident))

    def keyword_id(self, lib, key):
        return catalog_id(lib, key)

    def entries_for(self, lib):
        return [self.keyword_id(lib, kw.key) for kw in lib.keywords]

    def catalog_info(self, lib):
        return dict(lib.summary(), active=lib.version == self.versions.get(lib.name.casefold(), lib.version))

    @cached_property
    def bdd_tests(self):
        return bdd_tests(self)

    def summary(self):
        return dict(root=str(self.root), scenarios=self.scenarios, bdd_tests=list(self.bdd_tests.values()),
                    guides=list(self.guides.values()), nodes=[*self.nodes.values(), *self.archived.values()],
                    suites=[dict(s, tests=self.members.get(s["id"], [])) for s in self.suites.values()],
                    versions=self.versions, dependencies=self.dependencies,
                    catalogs=[self.catalog_info(c) for c in self.catalog_versions], issues=self.issues,
                    edges=[edge for rows in self.edges.values() for edge in rows])

    def context(self, ident):
        if ident in self.archived:
            return dict(definition=self.archived[ident], calls=[], usages=[], tests=[])
        if ident in self.guides:
            return dict(definition=self.guides[ident], calls=[], usages=[], tests=[])
        if ident in self.suites:
            return dict(definition=self.suites[ident], calls=[], usages=[], tests=[],
                        members=[self.nodes[k] for k in self.members.get(ident, ())])
        if ident not in self.nodes:
            raise ValueError("Unknown definition.")
        paths = {ident: None}
        todo = deque([ident])
        tests = []
        while todo:
            current = todo.popleft()
            for edge in self.reverse.get(current, []):
                caller = edge["caller"]
                if caller in paths:
                    continue
                paths[caller] = current
                if self.nodes[caller]["kind"] == "testcase":
                    path = []
                    node = caller
                    while node is not None:
                        path.append(self.nodes[node])
                        node = paths[node]
                    tests.append(dict(test=self.nodes[caller], path=path))
                todo.append(caller)
        return dict(definition=self.nodes[ident], suite=self.suites.get(self.parents.get(ident)), calls=[
            {**edge, "definition": self.nodes.get(edge["target"])} for edge in self.edges.get(ident, [])
        ], usages=[{**edge, "definition": self.nodes[edge["caller"]]}
                    for edge in self.reverse.get(ident, [])], tests=tests)

    def impact(self, name, old, new):
        left = select(self.comparison, name, old)
        right = select(self.comparison, name, new)
        if old == new:
            raise ValueError("Choose different versions.")
        items = []
        tests = {}
        for key, before, after, reasons in changes(left, right):
            ident = self.keyword_id(left, key)
            context = self.context(ident) if before and ident in self.nodes else {"usages": [], "tests": []}
            for test in context["tests"]:
                tests[test["test"]["id"]] = test["test"]
            items.append(dict(key=key, reasons=reasons, before=before, after=after,
                              usages=context["usages"], tests=context["tests"]))
        checks = findings(self, left, items)
        return dict(library=left.name, old=old, new=new, changes=items, tests=list(tests.values()),
                    findings=checks, breaking=sum(f["status"] == "breaking" for f in checks),
                    issues=self.issues, unresolved_calls=sum(
                        e["status"] != "resolved" for rows in self.edges.values() for e in rows))

    def similar(self, ident, limit=10):
        """Compare ordered call sequences. A match is a review candidate, not proof of equivalence."""
        from difflib import SequenceMatcher

        def sequence(k):
            return [(e["target"] or keyword_key(e["name"]), e["role"], e["arity"])
                    for e in self.edges.get(k, [])]

        if ident not in self.nodes:
            raise ValueError("Unknown definition.")
        target = sequence(ident)
        if len(target) < 2:
            return []
        rows = []
        for other, node in self.nodes.items():
            if other == ident or (node["kind"] == "testcase") != (self.nodes[ident]["kind"] == "testcase"):
                continue
            candidate = sequence(other)
            if len(candidate) < 2:
                continue
            score = SequenceMatcher(None, target, candidate, autojunk=False).ratio()
            if score >= 0.6:
                rows.append(dict(definition=node, similarity=round(score, 3)))
        return sorted(rows, key=lambda x: -x["similarity"])[:limit]


def analyze(root, catalogs, versions=None, *, plugins=False):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("Workspace root must be a directory.")
    return Graph(build_workspace_metadata(root, plugins=plugins), catalogs, versions)
