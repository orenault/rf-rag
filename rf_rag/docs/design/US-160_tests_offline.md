# US-160 — Tests hors ligne

Les tests de recherche utilisent un client Chroma en mémoire, des vecteurs
déterministes et des requêtes FastAPI locales. Ils interdisent les connexions
réseau pendant les requêtes. Les tests de la CLI simulent le transport HTTP.
Le test fonctionnel de ping utilise uniquement la boucle locale, sur un port
libre, et arrête le serveur au terme du test.

Avec les dépendances déjà installées :

```powershell
$env:RF_RAG_SEARCH_ENABLED='false'; uv run --offline --frozen --no-sync pytest -q -rs --pythonwarnings=error --tb=short
```

Sans `RF_RAG_TEST_MODEL`, les deux tests MiniLM réels sont ignorés. Pour les
exécuter, définir cette variable sur le dossier local du modèle avant pytest.
Aucun test ne télécharge le modèle.
