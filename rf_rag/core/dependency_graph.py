from collections import defaultdict

from rf_rag.core.keyword_names import keyword_key


class DependencyGraph:
    """Direct, non-recursive calls keyed by Robot Framework keyword identity."""

    def __init__(self):
        self.edges: dict[str, set[str]] = defaultdict(set)

    def add_dependency(self, caller: str, callee: str) -> None:
        self.edges[keyword_key(caller)].add(callee)

    def get_dependencies(self, keyword: str) -> list[str]:
        return sorted(self.edges.get(keyword_key(keyword), ()))
