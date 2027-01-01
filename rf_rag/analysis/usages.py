"""Read-only aggregation over independent, already resolved project graphs."""
from collections import defaultdict
from functools import cached_property

from .explorer import _key
from .graph import _id
from .libraries import _identity


def signature_of(catalog):
    return catalog.package, catalog.origin, _identity(catalog)


def _ref(node):
    return {k: node[k] for k in ("id", "name", "kind", "source", "line")}


class UsageIndex:
    def __init__(self, graphs):
        self.graphs = graphs
        self.groups = defaultdict(list)
        self.targets = {}
        for project, graph in graphs.items():
            catalogs = {(c.name.casefold(), c.version): signature_of(c)
                        for c in graph.catalogs}
            modules = {(p.library_name, p.path.relative_to(graph.root).as_posix()): p.digest
                       for p in graph.metadata.python_libraries}
            for ident, node in graph.nodes.items():
                kind, name = node["kind"], node["parent"]
                if kind == "library":
                    signature = catalogs[name.casefold(), node["version"]]
                elif kind == "python":
                    digest = modules.get((name, node["source"]))
                    # Older project snapshots have no source fingerprint. Never guess.
                    signature = digest or (project, ident)
                else:
                    continue
                group = _id("usage", kind, name.casefold(), signature, node["key"])
                self.targets[project, ident] = group
                self.groups[group].append((project, ident))

    @cached_property
    def rows(self):
        rows = []
        for group, targets in self.groups.items():
            nodes = [(self.graphs[p], k) for p, k in targets]
            node = nodes[0][0].nodes[nodes[0][1]]
            calls = sum(len(g.reverse.get(k, ())) for g, k in nodes)
            projects = len({p for p, k in targets if self.graphs[p].reverse.get(k)})
            names = [node["parent"], node["name"], node["version"] or ""]
            for graph, ident in nodes:
                names.extend(t["name"] for t in graph.nodes[ident]["translations"])
            row = dict(id=group, library=node["parent"], name=node["name"], version=node["version"],
                       kind=node["kind"], calls=calls, projects=projects)
            rows.append((row, _key(" ".join(names))))
        return sorted(rows, key=lambda pair: (-pair[0]["projects"], -pair[0]["calls"],
                                                pair[1], pair[0]["id"]))

    def search(self, query="", *, offset=0, limit=30, focus=None):
        """Show active usages by default, including uncalled definitions on explicit search."""
        key = _key(query)
        matches = [row for row, text in self.rows if key in text and (
            row["calls"] or key or row["id"] == focus)]
        if focus:
            matches.sort(key=lambda row: row["id"] != focus)
        return dict(total=len(matches), offset=offset, limit=limit, items=matches[offset:offset+limit])

    def detail(self, group):
        results = []
        for project, ident in self.groups.get(group, ()):
            graph = self.graphs[project]
            context = graph.context(ident)
            callers = defaultdict(list)
            for edge in context["usages"]:
                callers[edge["caller"]].append(edge["line"])
            usages = [dict(definition=_ref(graph.nodes[k]), lines=lines) for k, lines in callers.items()]
            tests = [dict(test=_ref(row["test"]), path=[_ref(n) for n in row["path"]])
                     for row in context["tests"]]
            results.append(dict(project=project, definition=_ref(context["definition"]),
                                usages=usages, tests=tests))
        return results
