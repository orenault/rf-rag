# US-161 — Recherche textuelle sans modèle d'embeddings

Rechercher des mots-clés et des cas de test sur un poste sans modèle local,
sans télécharger de données et sans retourner de distances artificielles.
Le DummyEmbedder sert aux tests, pas à calculer la pertinence.

## Utilisation

Le serveur peut être démarré avec sa configuration par défaut, sans modèle :

```powershell
rf-rag serve --no-reload --host 127.0.0.1 --port 8001
```

Depuis un autre terminal :

```powershell
rf-rag search "Keyword from resource" --mode text --root "tests/functionnal/data/index_local/workspace" --port 8001
```

La commande envoie GET /search avec mode=text. Le chemin root est celui du
serveur, relatif à son répertoire de lancement ou absolu. Sans root, le
répertoire de lancement est utilisé. Le serveur lit les fichiers du projet
à chaque requête, comme /context/keyword. Les modifications sont immédiatement
visibles. Le coût dépend de la taille du projet : sélectionner un dossier
précis. Ne donner accès à cette API locale qu'à des clients de confiance.

Aucun POST /index/local, modèle, accès externe ou appel à Chroma n'est requis.
RF_RAG_SEARCH_ENABLED ne contrôle que la recherche sémantique. Aucune
substitution automatique entre les deux modes.

## Classement

1. Nom complet, sans tenir compte de la casse, des espaces ou des underscores.
2. Nom partiel, avec la même normalisation.
3. Texte présent dans la documentation, sans tenir compte de la casse.

À égalité, le nom puis la source départagent les résultats. Le filtre doc_type
(keyword ou testcase) et la limite (1 à 50, 5 par défaut) s'appliquent aux
deux modes. Le texte des instructions RF n'est pas recherché. Le nom original
de chaque keyword est conservé. Voir [le contrat](US-162_search_contract.md).
