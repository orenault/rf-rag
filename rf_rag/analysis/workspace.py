from pathlib import Path

from rf_rag.analysis.catalog import Bundle, from_json, load
from rf_rag.analysis.features import scenarios
from rf_rag.analysis.environment import inspect_target
from rf_rag.analysis.graph import analyze
from rf_rag.analysis.libraries import bind, read_policy
from rf_rag.index.metadata_builder import build_workspace_metadata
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
    if demo:
        graph = analyze(root, catalogs, pins)
    else:
        root = Path(root).resolve()
        if not root.is_dir():
            raise ValueError("Workspace root must be a directory.")
        meta = build_workspace_metadata(root, plugins=plugins, languages=config.robot_languages)
        policy = read_policy(config.catalog_dir, root)
        if policy and versions:
            policy = policy.model_copy(update={"selected": {**policy.selected,
                                        **{k.casefold(): v for k, v in versions.items()}}})
        graph = bind(meta, catalogs, pins, policy=policy, target=inspect_target(config.target_python))
    graph.scenarios = scenarios(graph.root)
    return graph
