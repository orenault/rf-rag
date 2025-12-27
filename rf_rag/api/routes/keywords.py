from __future__ import annotations

from pathlib import Path
from typing import List, Literal, Optional

from fastapi import APIRouter, Query

from rf_rag.index.metadata_builder import build_workspace_metadata
from rf_rag.index.metadata import WorkspaceMetadata, KeywordMeta

router = APIRouter(prefix="/keywords", tags=["keywords"])


def _load_workspace(root: Path | None = None) -> WorkspaceMetadata:
    """
    Construit le WorkspaceMetadata à partir d'un répertoire.

    Pour le MVP v0.2.0, on scanne simplement "." par défaut.
    Les tests /keywords passent un root explicite.
    """
    base = root or Path(".")
    return build_workspace_metadata(base)


def _matches_query(text: Optional[str], query: str) -> bool:
    if not query:
        return True
    if not text:
        return False
    return query.lower() in text.lower()


def _serialize_keyword(kw: KeywordMeta) -> dict:
    """
    Forme de sortie attendue par les tests unitaires v0.2.0 :
    - name
    - kind  ("robot", "resource", "python")
    - parent (suite / resource / library)
    - path  (chemin du fichier)
    - lineno
    - documentation
    """
    return {
        "name": kw.name,
        "kind": kw.kind,
        "parent": kw.parent,
        "path": str(kw.source),
        "lineno": kw.lineno,
        "documentation": kw.documentation,
    }


@router.get("", summary="Lister les mots-clés RF indexés")
def list_keywords(
    query: str = Query(
        "",
        description="Filtre texte sur le nom et la documentation du mot-clé.",
    ),
    kind: Literal["all", "robot", "resource", "python"] = Query(
        "all",
        description="Filtre sur la provenance du mot-clé.",
    ),
    parent: Optional[str] = Query(
        None,
        description="Filtre sur le parent (suite, resource, librairie Python).",
    ),
    root: Optional[str] = Query(
        None,
        description="Racine du workspace à scanner (chemin absolu ou relatif).",
    ),
    limit: int = Query(
        50,
        ge=1,
        le=500,
        description="Nombre maximal d'éléments retournés.",
    ),
    offset: int = Query(
        0,
        ge=0,
        description="Décalage pour la pagination.",
    ),
):
    """
    Endpoint de lecture seule qui renvoie une vue agrégée des mots-clés connus
    dans le workspace (tests .robot, resources .resource, librairies Python).

    ⚠️ Important : ce contrat est aligné sur les tests unitaires existants,
    notamment `test_indexing_pipeline.py` et `test_keywords_endpoint.py`.
    """
    root_path = Path(root) if root else None
    meta = _load_workspace(root_path)

    items: List[KeywordMeta] = list(meta.keywords)

    # Filtre par origine
    if kind != "all":
        items = [kw for kw in items if kw.kind == kind]

    # Filtre sur le parent (suite/resource/lib)
    if parent:
        items = [kw for kw in items if kw.parent == parent]

    # Filtre texte (nom + documentation)
    if query:
        items = [
            kw
            for kw in items
            if _matches_query(kw.name, query)
            or _matches_query(kw.documentation, query)
        ]

    # Pagination
    slice_ = items[offset : offset + limit]

    # Sortie normalisée
    return [_serialize_keyword(kw) for kw in slice_]
