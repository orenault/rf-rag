from pathlib import Path

from rf_rag.analysis.catalog import Bundle, from_json, load
from rf_rag.analysis.features import scenarios
from rf_rag.analysis.graph import analyze
from rf_rag.config.settings import Settings


def workspace(root, config: Settings, *, demo=False, versions=None, plugins=False):
    if demo:
        root = Path(__file__).resolve().parents[1] / "web" / "demo"
        translations = (Bundle("fr", "1.0", root / "fr.json"),)
        catalogs = [from_json(root / f"orders-{n}.json", bundles=translations) for n in (1, 2)]
        pins = {"OrderTools": "1.0"}
    else:
        catalogs = load(config.catalog_dir)
        pins = dict(config.library_versions)
    if versions:
        pins.update({name.casefold(): value for name, value in versions.items()})
    graph = analyze(root, catalogs, pins, plugins=plugins and not demo)
    graph.scenarios = scenarios(graph.root)
    return graph
