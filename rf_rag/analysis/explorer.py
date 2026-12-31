"""One read-only workspace snapshot for Python, the terminal and the web explorer."""
from collections import Counter
import re
from dataclasses import dataclass
from functools import cached_property
from unicodedata import normalize

from rf_rag.analysis.graph import Graph
from rf_rag.analysis.insights import neighborhood, statistics
from rf_rag.core.keyword_names import keyword_key

KINDS = ("all", "local", "library", "testcase")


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
    row["usages"] = len(graph.reverse.get(node["id"], ()))
    translations = node["translations"]
    names = (node["name"], *(tr["name"] for tr in translations))
    sources = (node["parent"], node["source"], node["version"] or "")
    docs = " ".join([node["documentation"], *(tr.get("doc") or "" for tr in translations)])
    return _Entry(row, tuple(map(_key, names)), tuple(map(_key, sources)), _key(docs))


class Explorer:
    """Search and inspect a graph without HTTP, Chroma, or a model."""

    def __init__(self, graph: Graph):
        self.graph = graph

    @cached_property
    def _entries(self):
        entries = [_entry(self.graph, node) for node in self.graph.nodes.values()]
        return sorted(entries, key=lambda e: (-e.row["usages"], e.names[0], e.row["source"],
                                              e.row["version"] or "", e.row["id"]))

    @cached_property
    def libraries(self):
        return sorted({n["parent"] for n in self.graph.nodes.values()
                       if n["kind"] in {"library", "python"}}, key=str.casefold)

    def search(self, query="", *, kind="all", library=None, offset=0, limit=30):
        """Return a stable page. Exact names and translations precede documentation matches."""
        if kind not in KINDS or offset < 0 or not 1 <= limit <= 50:
            raise ValueError("Invalid kind, offset or limit (1–50).")
        q = _key(query)
        buckets = [[] for _ in range(5)]
        for entry in self._entries:
            row = entry.row
            if kind == "local" and row["kind"] in {"library", "testcase"}:
                continue
            if kind not in {"all", "local"} and row["kind"] != kind:
                continue
            if library and (row["kind"] not in {"library", "python"}
                            or row["parent"].casefold() != library.casefold()):
                continue
            rank = entry.rank(q)
            if rank is not None:
                buckets[rank].append(row)
        matches = [row for bucket in buckets for row in bucket]
        items = []
        for row in matches[offset:offset+limit]:
            item = row.copy()
            if q and q not in _key(row["name"]):
                for tr in self.graph.nodes[row["id"]]["translations"]:
                    if q in _key(tr["name"]):
                        item["alias"] = tr["name"]
                        break
            items.append(item)
        return dict(total=len(matches), offset=offset, limit=limit, items=items)

    def context(self, ident):
        return {**self.graph.context(ident), "similar": self.graph.similar(ident)}

    def diagram(self, ident, *, depth=2, direction="both"):
        return neighborhood(self.graph, ident, depth, direction)

    def statistics(self):
        return statistics(self.graph)

    def overview(self):
        """Ship lightweight references, not every docstring, call site and argument."""
        counts = Counter(n["kind"] for n in self.graph.nodes.values())
        return dict(nodes=[e.row for e in self._entries], libraries=self.libraries,
                    local=counts.total() - counts["library"] - counts["testcase"],
                    tests=counts["testcase"], scenarios=self.graph.scenarios,
                    catalogs=[c.summary() for c in self.graph.catalogs], versions=self.graph.versions)
