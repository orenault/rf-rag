from fastapi import APIRouter, Query
from rf_rag.index.dependency_graph_builder import build_dependency_graph
from rf_rag.index.metadata_builder import build_workspace_metadata

router = APIRouter(prefix='/context/keyword', tags=['context'])

@router.get('')
def context_keyword(name: str = Query(...)):
    metadata = build_workspace_metadata('.')
    graph = build_dependency_graph(metadata)
    return {
        'keyword': name,
        'calls': graph.get_dependencies(name)
    }
