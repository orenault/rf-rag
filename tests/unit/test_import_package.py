# tests/test_import_package.py


def test_import_rf_rag_package():
    """
    Test très simple : vérifier qu'on peut importer le package
    sans lever d'exception (chemin, __init__, etc.).
    """
    import rf_rag  # noqa: F401
