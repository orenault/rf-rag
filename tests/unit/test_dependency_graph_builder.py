from rf_rag.index.dependency_graph_builder import build_dependency_graph

class KW:
    def __init__(self, name, calls):
        self.name = name
        self.calls = calls

class Meta:
    def __init__(self, keywords):
        self.keywords = keywords

def test_builder():
    meta = Meta([KW('A', ['B'])])
    g = build_dependency_graph(meta)
    assert g.get_dependencies('A') == ['B']
