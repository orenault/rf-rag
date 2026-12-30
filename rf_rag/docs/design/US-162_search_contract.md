# US-162 — Contrat API stable pour /search

Objectif:
Stabiliser le format de réponse pour rf-mcp.

Le champ `limit` indique la limite effective. Si la requête ne la précise pas,
le serveur utilise `RF_RAG_SEARCH_TOP_K` (5 par défaut) dans les deux modes.

## Recherche sémantique (par défaut ou mode=semantic)

L'API répond en HTTP 200 avec `query`, `limit`, `filters`, `status` et
`results`. La réponse sémantique ne contient pas de champ `mode`.

| Statut | Signification |
| --- | --- |
| `disabled` | `RF_RAG_SEARCH_ENABLED=false`. Aucun accès à Chroma ni au modèle. |
| `not_indexed` | Recherche activée, mais aucun document indexé dans ce processus. Exécuter `POST /index/local`. |
| `ready` | Index disponible. Une liste vide signifie qu'aucun résultat ne respecte les filtres. |

Les deux premiers statuts renvoient `results=[]`. La CLI les signale comme
des erreurs distinctes. Si le modèle local est indisponible lorsqu'il est
nécessaire, l'API renvoie HTTP 503 avec un champ `detail`. Il n'y a pas de
bascule automatique en mode texte.

Chaque résultat sémantique contient `id`, `content`, `metadata` et `score`.
Les filtres incluent `type` si `doc_type` est précisé. La recherche porte sur
les workspaces indexés dans ce processus ; `root` est réservé au mode texte.

Pour une recherche de keywords ou une recherche sans filtre, les noms de
keywords exacts (casse, espaces et underscores ignorés) sont prioritaires,
même avec `limit=1`. Les autres résultats suivent l'ordre de proximité
vectorielle. Dans ce mode, une recherche de tests reste exclusivement vectorielle.

Si `RF_RAG_SEARCH_MAX_DISTANCE` est configuré, `filters.max_distance` indique
le seuil inclusif utilisé par la recherche activée. La priorité des noms
exacts ne s'applique qu'aux résultats respectant ce seuil.

Le champ `score` est toujours la distance Chroma, sans bonus. Il peut donc
augmenter ou diminuer entre le groupe des noms exacts et les autres résultats.
La clé de comparaison interne n'est pas exposée par l'API. Réindexer les
workspaces après la mise à jour pour renseigner cette clé.


## Recherche textuelle explicite (mode=text)

GET /search?q=KW2&mode=text&root=tests/functionnal/data/index_local/workspace

Le serveur retourne query, limit, filters (root résolu et type éventuel),
status=ready, mode=text et results. Chaque résultat contient id, content,
metadata et match (exact_name, name ou documentation). Il n'y a pas de score
en mode texte. Les identifiants sont communs aux deux modes pour un même
document dans le même projet. Une liste vide signifie qu'aucun document ne
correspond à la requête.

Une requête textuelle vide, un mode inconnu, un type de document invalide
en mode texte ou root avec le mode sémantique donnent HTTP 422. Un répertoire
invalide en mode texte donne HTTP 400. Les requêtes historiques sans mode
conservent le format et les statuts précédents avec la configuration par défaut.
