from rf_rag.core.dependency_graph import DependencyGraph

def test_simple_dependency():
    g = DependencyGraph()
    g.add_dependency('A', 'B')
    assert g.get_dependencies('A') == ['B']
