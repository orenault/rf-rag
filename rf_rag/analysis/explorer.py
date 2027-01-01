"""One read-only workspace snapshot for Python, the terminal and the web explorer."""
from collections import Counter
import re
from dataclasses import dataclass
from functools import cached_property
from unicodedata import normalize

from rf_rag.analysis.graph import Graph
from rf_rag.analysis.insights import neighborhood, statistics
from rf_rag.core.keyword_names import keyword_key

KINDS = ("all", "local", "library", "testcase", "suite", "guide", "keyword")


def _key(value):
    return keyword_key(re.sub(r"[\u0300-\u036f]", "", normalize("NFD", value)))


@dataclass(frozen=True)
class _Entry:
    row: dict
    names: tuple[str, ...]
    sources: tuple[str, ...]
    docs: str

    def rank(self, query):
        if not query or query in self.names:
            return 0
        if any(name.startswith(query) for name in self.names):
            return 1
        if any(query in name for name in self.names):
            return 2
        if any(query in source for source in self.sources):
            return 3
        if query in self.docs:
            return 4
        return None


def _entry(graph, node):
    row = {k: node[k] for k in ("id", "name", "kind", "parent", "version", "source", "line")}
    if "project" in node:
        row.update(project=node["project"], project_label=node["project_label"])
    if "projects" in node:
        row["project_count"] = len(node["projects"])
    if "active" in node:
        row["active"] = node["active"]
    if "availability" in node:
        row["availability"] = node["availability"]
        row["origin"] = node["origin"]
    row["usages"] = len(graph.reverse.get(node["id"], ()))
    translations = node["translations"]
    names = (node["name"], *(tr["name"] for tr in translations))
    sources = (node["parent"], node["source"], node["version"] or "", node.get("project_label", ""))
    docs = " ".join([node["documentation"], *(tr.get("doc") or "" for tr in translations)])
    return _Entry(row, tuple(map(_key, names)), tuple(map(_key, sources)), _key(docs))


class Explorer:
    """Search and inspect a graph without HTTP, Chroma, or a model."""

    def __init__(self, graph: Graph):
        self.graph = graph

    @cached_property
    def _entries(self):
        entries = [_entry(self.graph, node) for node in self.graph.nodes.values()]
        entries.extend(_entry(self.graph, node) for node in self.graph.archived.values())
        return sorted(entries, key=lambda e: (e.row.get("active") is False, -e.row["usages"], e.names[0], e.row["source"],
                                              e.row["version"] or "", e.row["id"]))

    @cached_property
    def _suites(self):
        rows = [_entry(self.graph, n) for n in self.graph.suites.values()]
        for entry in rows:
            entry.row["test_count"] = len(self.graph.members.get(entry.row["id"], ()))
        return sorted(rows, key=lambda e: (e.names[0], e.row["source"]))

    @cached_property
    def _guides(self):
        return [_entry(self.graph, node) for node in self.graph.guides.values()]

    @cached_property
    def libraries(self):
        return sorted({n["parent"] for n in self.graph.nodes.values()
                       if n["kind"] in {"library", "python"}}, key=str.casefold)

    def search(self, query="", *, kind="all", library=None, version=None, offset=0, limit=30, active_only=False):
        """Return a stable page. Exact names and translations precede documentation matches."""
        if kind not in KINDS or offset < 0 or not 1 <= limit <= 50:
            raise ValueError("Invalid kind, offset or limit (1–50).")
        q = _key(query)
        buckets = [[] for _ in range(5)]
        entries = {"suite": self._suites, "guide": self._guides}.get(kind, self._entries)
        for entry in entries:
            row = entry.row
            if active_only and row.get("active") is False:
                continue
            if kind == "local" and row["kind"] in {"library", "testcase"}:
                continue
            if kind == "keyword" and row["kind"] == "testcase":
                continue
            if kind not in {"all", "local", "keyword"} and row["kind"] != kind:
                continue
            if library and (row["kind"] not in {"library", "python"}
                            or row["parent"].casefold() != library.casefold()):
                continue
            if version and row["version"] != version:
                continue
            rank = entry.rank(q)
            if rank is not None:
                buckets[rank].append(row)
        matches = [row for bucket in buckets for row in bucket]
        items = []
        for row in matches[offset:offset+limit]:
            item = row.copy()
            if q and q not in _key(row["name"]):
                for tr in self.graph.definition(row["id"])["translations"]:
                    if q in _key(tr["name"]):
                        item["alias"] = tr["name"]
                        break
            items.append(item)
        return dict(total=len(matches), offset=offset, limit=limit, items=items)

    def evidence(self, query="", *, kind="keyword", library=None, version=None, offset=0, limit=10):
        """Return source passages and signatures, not instructions or executable code."""
        page = self.search(query, kind=kind, library=library, version=version, offset=offset, limit=limit,
                           active_only=not version)
        for row in page["items"]:
            node = self.graph.definition(row["id"])
            row.update(node)
            row["documentation"] = node["documentation"][:4000]
            row["truncated"] = len(node["documentation"]) > 4000
            if node["kind"] in {"robot", "resource", "testcase"}:
                row["steps"] = [{k: edge[k] for k in ("name", "role", "line", "target", "status")}
                                for edge in self.graph.edges.get(node["id"], ())]
                if node["id"] in self.graph.bdd_tests:
                    row["bdd"] = self.graph.bdd_tests[node["id"]]
        return page

    def context(self, ident):
        return {**self.graph.context(ident),
                "similar": self.graph.similar(ident) if ident in self.graph.nodes else []}

    def diagram(self, ident, *, depth=2, direction="both"):
        return neighborhood(self.graph, ident, depth, direction, projects=getattr(self.graph, "projects", None))

    def statistics(self):
        return statistics(self.graph)

    def overview(self):
        """Ship lightweight references, not every docstring, call site and argument."""
        counts = Counter(e.row["kind"] for e in self._entries)
        return dict(nodes=[e.row for e in self._entries], suites=[e.row for e in self._suites],
                    libraries=self.libraries, guides=[e.row for e in self._guides],
                    local=counts.total() - counts["library"] - counts["testcase"],
                    total_keywords=counts.total() - counts["testcase"],
                    tests=counts["testcase"], scenarios=self.graph.scenarios,
                    bdd_tests=list(self.graph.bdd_tests.values()),
                    catalogs=[self.graph.catalog_info(c) for c in self.graph.catalog_versions], versions=self.graph.versions)
