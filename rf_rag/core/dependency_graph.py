from collections import defaultdict

class DependencyGraph:
    def __init__(self):
        self.edges = defaultdict(set)

    def add_dependency(self, caller: str, callee: str):
        self.edges[caller].add(callee)

    def get_dependencies(self, keyword: str):
        return sorted(self.edges.get(keyword, []))
