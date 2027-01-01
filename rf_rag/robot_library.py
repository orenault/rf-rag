"""Robot Framework keywords backed by the in-process RF-RAG HTTP API."""
from fastapi.testclient import TestClient

from rf_rag import __version__
from rf_rag.api.server import create_app


class RFRagLibrary:
    """Exercise RF-RAG without launching a server or opening a network port.

    Import with `Library    rf_rag.robot_library.RFRagLibrary    WITH NAME    RAG`.
    The library uses the current process configuration. Use an isolated workspace
    and a dedicated Chroma store when testing semantic indexing.
    """

    ROBOT_LIBRARY_SCOPE = "SUITE"
    ROBOT_LIBRARY_VERSION = __version__

    def __init__(self):
        self._app = create_app()

    def _request(self, path: str, *, body: dict | None = None, **params):
        query = {key: value for key, value in params.items() if value is not None}
        with TestClient(self._app) as client:
            if body is None:
                response = client.get(path, params=query)
            else:
                response = client.post(path, json=body)
        payload = response.json()
        if response.status_code != 200:
            detail = payload.get("detail") if isinstance(payload, dict) else payload
            raise AssertionError(f"{path}: HTTP {response.status_code}: {detail}")
        return payload

    def get_service_status(self) -> dict:
        """Return the service name, version and health status."""
        return self._request("/ping")

    def index_local_workspace(self, root: str = ".") -> dict:
        """Index a local workspace and return the inventory and counts."""
        return self._request("/index/local", body={"root": root})

    def search_documents(
        self, query: str, mode: str = "text", root: str | None = None,
        doc_type: str | None = None, limit: int | None = None,
    ) -> dict:
        """Return the search status and ranked results. Use a root only for text mode."""
        return self._request("/search", q=query, mode=mode, root=root, doc_type=doc_type, limit=limit)

    def list_keywords(self, root: str = ".", query: str = "", kind: str = "all") -> list:
        """Return keyword definitions, optionally filtered by text or origin."""
        return self._request("/keywords", root=root, query=query, kind=kind)

    def list_test_cases(self, root: str = ".", query: str = "") -> list:
        """Return test cases from the given workspace."""
        return self._request("/tests", root=root, query=query)

    def list_libraries(self, root: str = ".") -> list:
        """Return Python libraries discovered without executing their modules."""
        return self._request("/libraries", root=root)

    def get_keyword_context(self, name: str, root: str = ".") -> dict:
        """Return the keyword name and its direct, deduplicated calls."""
        return self._request("/context/keyword", name=name, root=root)

    def get_full_context(self, name: str, root: str = ".", source: str | None = None,
                         version: str | None = None) -> dict:
        """Resolve a single definition and return its calls, usages and affected tests."""
        return self._request("/context/full", name=name, root=root, source=source, version=version)

    def analyze_workspace(self, root: str = ".") -> dict:
        """Return the static graph, RF BDD tests and any external .feature scenarios."""
        return self._request("/analysis/graph", root=root)

    def compare_library_versions(self, library: str, old: str, new: str, root: str = ".") -> dict:
        """Compare two imported versions and trace affected tests."""
        return self._request("/analysis/impact", library=library, old=old, new=new, root=root)

    def get_index_statistics(self) -> dict:
        """Return catalogue counts and the state of the optional vector index."""
        return self._request("/stats", index=True)
