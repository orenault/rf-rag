# US-158 — Configuration de la recherche

Ces variables d'environnement se définissent sur le serveur RF-RAG avant
son démarrage. Elles ne nécessitent pas de reconstruire l'index.

| Variable | Défaut | Effet |
| --- | --- | --- |
| `RF_RAG_SEARCH_ENABLED` | `false` | Active l'indexation vectorielle et la recherche sémantique. |
| `RF_RAG_SEARCH_TOP_K` | `5` | Nombre maximal de résultats (1 à 50) dans les deux modes. |
| `RF_RAG_SEARCH_MAX_DISTANCE` | Aucun seuil | Distance Chroma maximale, finie et positive ou nulle, en mode sémantique uniquement. |

Le paramètre API `limit` et l'option CLI `--limit` remplacent la limite par
défaut pour une requête. Sans cette option, la CLI laisse le serveur décider.

Le champ `score` est une distance : plus elle est faible, plus le résultat
est proche. Si un seuil est configuré, seuls les résultats dont la distance
est inférieure ou égale à ce seuil sont retenus, y compris pour un nom exact.
Le filtre s'applique avant la sélection des résultats. L'API indique le seuil
dans `filters.max_distance` quand la recherche sémantique est activée et le
seuil configuré. Un index non vide sans résultat admissible renvoie
`status=ready` et `results=[]`.

En mode texte, ni le modèle ni le seuil de distance ne sont utilisés.
