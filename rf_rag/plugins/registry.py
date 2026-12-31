"""Load only trusted, explicitly enabled entry points from installed packages."""
from dataclasses import replace
from importlib.metadata import entry_points
from pathlib import Path

from rf_rag.plugins.base import BasePluginIndexer, PluginDocument


class PluginError(RuntimeError):
    """An enabled plugin is unavailable, ambiguous or returned unusable data."""


class PluginRegistry:
    def __init__(self) -> None:
        self._plugins: dict[str, BasePluginIndexer] = {}

    def register(self, plugin: BasePluginIndexer) -> None:
        name = getattr(plugin, "name", None)
        if not isinstance(plugin, BasePluginIndexer) or not isinstance(name, str) or not name.strip():
            raise PluginError("Expected a named BasePluginIndexer.")
        if plugin.name in self._plugins:
            raise PluginError(f"Duplicate plugin: {plugin.name}.")
        self._plugins[plugin.name] = plugin

    @classmethod
    def discover(cls, enabled: tuple[str, ...]) -> "PluginRegistry":
        registry = cls()
        if not enabled:
            return registry
        try:
            available = entry_points(group="rf_rag.plugins")
        except Exception as exc:
            raise PluginError("Cannot discover RF-RAG plugins.") from exc
        for name in enabled:
            matches = [point for point in available if point.name == name]
            if not matches:
                raise PluginError(f"Plugin '{name}' is not installed.")
            if len(matches) > 1:
                raise PluginError(f"Multiple entry points for plugin '{name}'.")
            try:
                target = matches[0].load()
                plugin = target() if isinstance(target, type) else target
                registry.register(plugin)
                if plugin.name != name:
                    raise PluginError("The plugin name must match its entry point.")
            except Exception as exc:
                raise PluginError(f"Cannot load plugin '{name}'.") from exc
        return registry

    def index(self, root: Path) -> list[tuple[str, PluginDocument]]:
        """Validate every contribution before exposing any of them to the caller."""
        root = root.resolve()
        results = []
        for name, plugin in self._plugins.items():
            try:
                supported = plugin.can_index(str(root))
                if not isinstance(supported, bool):
                    raise TypeError("can_index must return a boolean.")
                if not supported:
                    continue
                documents = plugin.index(str(root))
                if not isinstance(documents, list):
                    raise TypeError("Expected a list of PluginDocument objects.")
                seen = set()
                for doc in documents:
                    source = _source(root, doc)
                    identity = (doc.type, source, doc.name)
                    if identity in seen:
                        raise ValueError("Duplicate plugin document.")
                    seen.add(identity)
                    results.append((name, replace(doc, source=source)))
            except Exception as exc:
                # The underlying exception may contain source text or credentials.
                raise PluginError(f"Plugin '{name}' could not index this workspace.") from exc
        return results


def _source(root: Path, doc: PluginDocument) -> Path:
    if not isinstance(doc, PluginDocument) or doc.type not in ("keyword", "testcase"):
        raise ValueError("Expected a keyword or testcase PluginDocument.")
    if not isinstance(doc.name, str) or not doc.name.strip():
        raise ValueError("Missing document name.")
    if doc.documentation is not None and not isinstance(doc.documentation, str):
        raise ValueError("Expected text documentation.")
    if doc.lineno is not None and (type(doc.lineno) is not int or doc.lineno < 1):
        raise ValueError("Invalid source line.")
    if not isinstance(doc.calls, (list, tuple)) or (doc.type == "testcase" and doc.calls):
        raise ValueError("Invalid keyword calls.")
    if any(not isinstance(call, str) or not call.strip() for call in doc.calls):
        raise ValueError("Expected non-empty keyword names.")
    source = (root / doc.source).resolve()
    if not source.is_relative_to(root) or not source.is_file():
        raise ValueError("Expected a file inside the workspace.")
    return source
