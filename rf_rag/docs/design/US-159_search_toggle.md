# US-159 — Désactivation explicite de la recherche sémantique

`RF_RAG_SEARCH_ENABLED=false` est la valeur par défaut. `POST /index/local`
construit les métadonnées sans écrire de vecteurs. `GET /search?q=Log` renvoie
HTTP 200, `status=disabled` et `results=[]`. La CLI explique comment activer
la recherche et termine avec le code 1.

Le mode texte reste disponible sans index ni modèle. Voir le
[contrat de recherche](US-162_search_contract.md).
