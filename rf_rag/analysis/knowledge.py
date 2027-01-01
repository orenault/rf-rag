"""Combine existing evidence, never resolve an import in a different project."""
from collections import defaultdict
from pathlib import Path

from rf_rag.index.metadata import WorkspaceMetadata
from .graph import Graph, _id, library_node
from .usages import UsageIndex, signature_of


class Knowledge(Graph):
    """Read-only view. A saved export is searchable even when not active in any project."""

    def __init__(self, projects):
        super().__init__(WorkspaceMetadata(Path(".")), [])
        projects = tuple(projects)
        self.projects = {key: label for key, label, _ in projects}
        self.graphs = {key: graph for key, _, graph in projects}
        self.ids = {}
        self.catalog_projects = defaultdict(list)
        self.signatures = {}
        self.catalog_keys = {}
        index = UsageIndex(self.graphs)
        for key, label, graph in projects:
            self._include(key, label, graph, index)
        self.catalogs = list(self.catalog_keys.values())
        self.comparison = self.catalogs
        self.inventory = self.catalogs

    def _include(self, project, label, graph, index):
        origin = dict(project=project, project_label=label)
        for attr in ("robot_suites", "resource_files", "python_libraries"):
            getattr(self.metadata, attr).extend(getattr(graph.metadata, attr))
        for attr in ("scenarios", "issues", "dependencies"):
            getattr(self, attr).extend(dict(row, **origin) for row in getattr(graph, attr))

        def mapped(ident):
            return self.ids[project, ident]

        for ident, suite in graph.suites.items():
            ref = self.ids[project, ident] = _id("suite", project, ident)
            self.suites[ref] = dict(suite, id=ref, **origin)
        for ident, node in graph.nodes.items():
            ref = self.ids[project, ident] = index.targets.get((project, ident)) or _id(project, ident)
            if node["kind"] in {"library", "python"}:
                entry = self.nodes.setdefault(ref, dict(node, id=ref, projects=[], translations=[]))
                entry["projects"].append(dict(origin, source=node["source"], id=ident,
                                              availability=node.get("availability")))
                # Project settings do not describe the environment of the other callers.
                entry.pop("availability", None)
                for tr in node["translations"]:
                    if tr not in entry["translations"]:
                        entry["translations"].append(tr)
            else:
                self.nodes[ref] = dict(node, id=ref, **origin)
            if ident in graph.steps:
                self.steps[ref] = graph.steps[ident]
        for test, suite in graph.parents.items():
            self.members[mapped(suite)].append(mapped(test))
            self.parents[mapped(test)] = mapped(suite)
        for ident, edges in graph.edges.items():
            for edge in edges:
                target = mapped(edge["target"]) if edge["target"] else None
                row = dict(edge, caller=mapped(ident), target=target, **origin,
                           candidates=[mapped(k) for k in edge["candidates"]])
                self.edges[mapped(ident)].append(row)
                if target:
                    self.reverse[target].append(row)

        # Do not let an inactive export satisfy a project's imports.
        active = {id(lib) for lib in graph.catalogs}
        for lib in (*graph.catalogs, *graph.comparison):
            signature = signature_of(lib)
            if id(lib) in active:
                self.catalog_projects[signature].append(project)
                active.remove(id(lib))
            if signature in self.catalog_keys:
                continue
            self.catalog_keys[signature] = lib
            self.signatures[id(lib)] = signature
            for kw in lib.keywords:
                ref = _id("usage", "library", lib.name.casefold(), signature, kw.key)
                if ref not in self.nodes:
                    self.nodes[ref] = dict(library_node(lib, kw, ref), projects=[])

    def keyword_id(self, lib, key):
        return _id("usage", "library", lib.name.casefold(), self.signatures[id(lib)], key)

    def catalog_info(self, lib):
        projects = self.catalog_projects.get(self.signatures[id(lib)], [])
        return dict(lib.summary(), projects=projects, active=bool(projects))
