from rf_rag.core.dependency_graph import DependencyGraph

def build_dependency_graph(metadata):
    graph = DependencyGraph()
    for kw in metadata.keywords:
        for called in getattr(kw, 'calls', []):
            graph.add_dependency(kw.name, called)
    return graph
