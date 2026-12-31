"""Small, explicit syntax dictionaries. Library translations are independent."""
SYNTAX = {
    "fr": {
        "paramètres": "Settings", "cas de test": "Test Cases", "unités de test": "Test Cases",
        "mots-clés": "Keywords", "tâches": "Tasks", "ressource": "Resource",
        "bibliothèque": "Library", "[arguments]": "[Arguments]", "[documentation]": "[Documentation]",
        "[mise en place]": "[Setup]", "[démontage]": "[Teardown]",
    },
    "de": {
        "einstellungen": "Settings", "testfälle": "Test Cases", "aufgaben": "Tasks", "schlüsselwörter": "Keywords",
        "ressource": "Resource", "bibliothek": "Library", "[argumente]": "[Arguments]",
        "[dokumentation]": "[Documentation]", "[vorbereitung]": "[Setup]", "[nachbereitung]": "[Teardown]",
    },
}


def syntax(lines):
    for line in lines:
        if line.strip().startswith("***"):
            break
        if line.strip().casefold().startswith("language:"):
            language = line.split(":", 1)[1].strip().lower().split("-")[0]
            return SYNTAX.get(language, {})
    return {}
