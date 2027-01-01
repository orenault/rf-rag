"""Verify or refresh the passive reference using the trusted, optional RF test environment."""
import json
from pathlib import Path
import sys

import robot
from robot.conf.languages import Language, Languages

REFERENCE = Path(__file__).resolve().parents[2] / "rf_rag/data/reference/languages.json"
PHASES = ("given", "when", "then", "and", "but")


def reference():
    data = {}
    for cls in sorted(Language.__subclasses__(), key=lambda c: c.code):
        lang = cls()
        rf = Languages([lang], add_english=False)
        data[lang.code] = dict(
            name=lang.name,
            headers={n: v for n, v in lang.headers.items() if n and n != v},
            settings={n: v for n, v in lang.settings.items() if n and n != v},
            aliases={n: rf.headers[n.title()] for n in lang.deprecations if n.title() in rf.headers},
            prefixes={phase: list(getattr(lang, phase + "_prefixes")) for phase in PHASES},
        )
    return dict(version=robot.__version__, languages=data)


def check():
    saved = json.loads(REFERENCE.read_text(encoding="utf-8"))
    actual = reference()
    if saved != actual:
        raise AssertionError(f"Compare RF {actual['version']} with the bundled language table "
                             f"({saved['version']}) before updating it.")
    count = sum(len(lang().bdd_prefixes) for lang in Language.__subclasses__())
    print(f"RF {robot.__version__}: {len(actual['languages'])} languages and {count} BDD prefixes checked.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        REFERENCE.write_text(json.dumps(reference(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    check()
