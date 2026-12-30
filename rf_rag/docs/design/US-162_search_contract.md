# US-162 — Contrat API stable pour /search

Objectif:
Stabiliser le format de réponse pour rf-mcp.

## Ordre des résultats

Pour une recherche de keywords ou une recherche sans filtre, les noms de
keywords exacts (casse, espaces et underscores ignorés) sont prioritaires,
même avec `limit=1`. Les autres résultats suivent l'ordre de proximité
vectorielle. Une recherche de tests reste exclusivement vectorielle.

Le champ `score` est toujours la distance Chroma, sans bonus. Il peut donc
augmenter ou diminuer entre le groupe des noms exacts et les autres résultats.
La clé de comparaison interne n'est pas exposée par l'API. Réindexer les
workspaces après la mise à jour pour renseigner cette clé.
