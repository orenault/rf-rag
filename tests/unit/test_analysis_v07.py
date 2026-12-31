from pathlib import Path
import json
import subprocess
import sys

from click.testing import CliRunner
from fastapi.testclient import TestClient
import pytest

from rf_rag.analysis.catalog import Bundle, from_json, load, save, changes
from rf_rag.analysis.features import scenarios
from rf_rag.analysis.graph import analyze
from rf_rag.analysis.workspace import workspace
from rf_rag.api.server import create_app
from rf_rag.cli.main import cli
from rf_rag.config.settings import Settings
from rf_rag.web.app import create_web

DEMO = Path(__file__).resolve().parents[2] / "rf_rag" / "web" / "demo"


def write(path, content):
    path.write_text(content, encoding="utf-8")
    return path


def export(path, *, name="Invoice", version="1", rows=None):
    if rows is None:
        rows = [dict(name="Pay Invoice", method="pay", args=[{"repr": "amount: int"}], doc="Pay.")]
    return write(path, json.dumps(dict(name=name, version=version, keywords=rows)))


def test_import_or_replay_without_code_or_overwrite(tmp_path):
    source = export(tmp_path / "lib.json")
    fr = write(tmp_path / "fr.json", '{"__intro__":{}, "pay":{"name":"Payer"}}')
    de = write(tmp_path / "de.json", '{"pay":"Bezahlen"}')
    lib = from_json(source, bundles=(Bundle("fr", "3", fr), Bundle("de", "1.1", de)))
    store = tmp_path / "store"
    save(store, lib)
    save(store, lib)
    assert load(store) == [lib]
    assert lib.keywords[0].args == ("amount: int",)
    assert lib.keywords[0].label("de") == "Bezahlen"
    assert lib.summary()["languages"] == ["de@1.1", "fr@3"]
    with pytest.raises(ValueError, match="different content"):
        save(store, from_json(source))
    assert load(store) == [lib]


@pytest.mark.parametrize("names", [["Pay", "p_ay"], ["My KW", "My_kw"], ["_", "Log"]])
def test_bad_identity(tmp_path, names):
    with pytest.raises(ValueError):
        from_json(export(tmp_path / "one.json", rows=[{"name": name} for name in names]))


def test_no_guessing_version_or_translation(tmp_path):
    source = export(tmp_path / "lib.json", version="")
    with pytest.raises(ValueError, match="version"):
        from_json(source)
    lib = from_json(source, "0.9")
    assert lib.version == "0.9"
    with pytest.raises(ValueError, match="mismatch"):
        from_json(export(source), "2")
    fr = write(tmp_path / "fr.json", '{"unrelated":"Payer"}')
    with pytest.raises(ValueError, match="unique"):
        from_json(source, bundles=(Bundle("fr", "4", fr),))


def test_rename_keeps_only_explicit_method_identity(tmp_path):
    one = from_json(export(tmp_path / "l.json"))
    two = from_json(export(tmp_path / "r.json", version="2", rows=[
        dict(name="Pay Now", method="pay", args=["amount", "currency"], doc="New", deprecated=True)]))
    assert next(changes(one, two))[-1] == ["renamed", "signature", "deprecated", "documentation"]


def test_context_and_impact_for_translated_calls():
    graph = workspace(".", Settings(), demo=True)
    report = graph.impact("OrderTools", "1.0", "2.0")
    assert len(report["tests"]) == 4
    change = next(c for c in report["changes"] if c["reasons"] == ["signature"])
    assert len(change["tests"]) == 3
    assert {e["name"] for e in change["usages"]} == {"Orders.Submit Order", "Commandes.Valider la commande"}
    assert next(c for c in report["changes"] if c["reasons"] == ["added"])["tests"] == []
    assert graph.scenarios[0]["name"] == "Achat en magasin"
    assert len(graph.scenarios[0]["steps"]) == 3
    assert not graph.issues
    assert all(e["status"] == "resolved" for e in graph.summary()["edges"])


def test_gherkin_paths_use_the_same_resolved_root_as_the_scanner(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write(tmp_path / "login.feature", "Feature: Login\nScenario: One")
    assert scenarios(Path("."))[0]["source"] == "login.feature"


def test_homonyms_scopes_cycles_and_dynamic_calls(tmp_path):
    for name in ("red", "blue"):
        write(tmp_path / f"{name}.resource", "*** Keywords ***\nCheck\n    Check\n")
    write(tmp_path / "suite.robot", "*** Settings ***\nResource    red.resource\n"
          "Resource    blue.resource\n*** Test Cases ***\nSmoke\n    Check\n    red.Check\n"
          "    ${dynamic}\n    [Teardown]    blue.Check\n")
    graph = analyze(tmp_path, [])
    tc = next(n for n in graph.nodes.values() if n["kind"] == "testcase")
    calls = graph.context(tc["id"])["calls"]
    assert [c["status"] for c in calls] == ["ambiguous", "resolved", "dynamic", "resolved"]
    assert len(calls[0]["candidates"]) == 2 and calls[0]["target"] is None
    assert calls[-1]["role"] == "teardown"
    for name in ("red", "blue"):
        n = next(n for n in graph.nodes.values() if n["parent"] == name)
        ctx = graph.context(n["id"])
        assert len(ctx["tests"]) == 1
        assert [e["name"] for e in ctx["usages"]] == ["Check", name + ".Check"]


def test_import_pin_and_absent_library(tmp_path):
    libs = [from_json(export(tmp_path / (v + ".json"), version=v)) for v in ("1", "2")]
    write(tmp_path / "a.robot", "*** Settings ***\nLibrary    Invoice\n*** Test Cases ***\nPay\n"
          "    Pay Invoice    4\n    ...    USD\n")
    graph = analyze(tmp_path, libs)
    assert graph.issues[0]["status"] == "version_required"
    graph = analyze(tmp_path, libs, {"Invoice": "2"})
    edge = graph.summary()["edges"][0]
    assert edge["arity"] == 2 and graph.nodes[edge["target"]]["version"] == "2"


def test_api_collisions_and_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("RF_RAG_CATALOG_DIR", str(tmp_path / "store"))
    for name in ("a", "b"):
        write(tmp_path / (name + ".resource"), "*** Keywords ***\nPay Now\n    Log    hello\n")
    with TestClient(create_app()) as api:
        args = {"root": str(tmp_path), "name": "pay_now"}
        assert api.get("/context/full", params=args).status_code == 409
        ctx = api.get("/context/full", params={**args, "source": "a.resource"}).json()
        assert ctx["definition"]["parent"] == "a"
        assert api.get("/context/full", params={**args, "name": "unknown"}).status_code == 404
        assert api.get("/context/full", params={"root": str(tmp_path)}).status_code == 422
        assert api.get("/catalogs").json() == []
        assert api.get("/analysis/impact", params={"library": "missing", "old": "1", "new": "2",
                                                   "root": str(tmp_path)}).status_code == 422


def test_catalog_cli_and_api(tmp_path, monkeypatch):
    monkeypatch.setenv("RF_RAG_CATALOG_DIR", str(tmp_path / "store"))
    runner = CliRunner()
    for i in [1, 2]:
        result = runner.invoke(cli, ["catalog", "import", str(DEMO / f"orders-{i}.json"),
                                     "--translation", f"fr:1.0:{DEMO / 'fr.json'}"])
        assert result.exit_code == 0, result.output
    assert len(json.loads(runner.invoke(cli, ["catalog", "list"]).output)) == 2
    params = dict(root=str(DEMO), library="OrderTools", old="1.0", new="2.0")
    with TestClient(create_app()) as api:
        assert len(api.get("/analysis/impact", params=params).json()["tests"]) == 4
        assert len(api.get("/catalogs").json()) == 2
        response = api.get("/context/full", params={"root": str(DEMO), "name": "Valider la commande",
                                                    "version": "1.0"})
        assert response.json()["definition"]["name"] == "Submit Order"
    result = runner.invoke(cli, ["catalog", "diff", "OrderTools", "1.0", "2.0", "--root", str(DEMO)])
    assert len(json.loads(result.output)["tests"]) == 4


def test_doctor_read_only_and_missing_model(tmp_path, monkeypatch):
    monkeypatch.setenv("RF_RAG_CATALOG_DIR", str(tmp_path / "catalog"))
    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "true")
    monkeypatch.setenv("RF_RAG_EMBEDDINGS_MODEL", str(tmp_path / "model"))
    result = CliRunner().invoke(cli, ["doctor", "--json", "--root", str(tmp_path)])
    assert result.exit_code == 1
    assert any(c["check"] == "embeddings" and c["status"] == "error" for c in json.loads(result.output)["checks"])
    assert not list(tmp_path.iterdir())


def test_doctor_invalid_config(tmp_path, monkeypatch):
    monkeypatch.setenv("RF_RAG_CONFIG", str(write(tmp_path / "bad.toml", "[invalid]\n")))
    result = subprocess.run([sys.executable, "-m", "rf_rag.cli.main", "doctor", "--json"],
                            capture_output=True, check=False)
    assert result.returncode == 1
    assert json.loads(result.stdout)["checks"][0]["check"] == "configuration"


def test_web_single_workspace_and_no_html_injection(tmp_path):
    write(tmp_path / "a.robot", "*** Test Cases ***\n<script>alert(1)</script>\n    Log    Test\n")
    with TestClient(create_web(tmp_path, Settings(catalog_dir=tmp_path / "store")),
                    base_url="http://127.0.0.1") as api:
        page = api.get("/")
        assert page.status_code == 200 and "<script>alert" not in page.text
        assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
        assert api.get("/api/workspace", headers={"sec-fetch-site": "cross-site"}).status_code == 403
        assert api.get("/api/workspace", headers={"host": "foreign.example"}).status_code == 400
        assert api.get("/assets/unknown.txt").status_code == 404
        assert api.post("/api/workspace").status_code == 405
        assert api.get("/api/workspace", params={"root": str(DEMO)}).json()["nodes"][0]["source"] == "a.robot"


def test_web_demo_assets_navigation_and_similarity(tmp_path):
    with TestClient(create_web(tmp_path, Settings(catalog_dir=tmp_path / "store"), demo=True),
                    base_url="http://localhost") as api:
        for name in ["app.js", "style.css", "messages.json"]:
            assert api.get("/assets/" + name).status_code == 200
        locales = api.get("/assets/messages.json").json()
        assert locales["fr"].keys() == locales["en"].keys() == locales["de"].keys()
        nodes = api.get("/api/workspace").json()["nodes"]
        guest = next(n for n in nodes if n["name"] == "Guest checkout")
        ctx = api.get("/api/context/" + guest["id"]).json()
        assert ctx["similar"][0]["definition"]["name"] == "Member checkout"
        assert ctx["similar"][0]["similarity"] == 1
        report = api.get("/api/impact?library=OrderTools&old=1.0&new=2.0")
        assert len(report.json()["tests"]) == 4
        assert api.get("/api/doctor").status_code == 200
        assert api.get("/api/context/unknown").status_code == 404
    assert not list(tmp_path.iterdir())


def test_catalog_search_is_opt_in_and_links_to_context(tmp_path, monkeypatch):
    folder = tmp_path / "store"
    monkeypatch.setenv("RF_RAG_CATALOG_DIR", str(folder))
    fr = write(tmp_path / "fr.json", '{"pay":"Payer"}')
    save(folder, from_json(export(tmp_path / "pay.json"), bundles=(Bundle("fr", "1.0", fr),)))
    with TestClient(create_app()) as api:
        params = dict(root=str(tmp_path), q="Payer", mode="text")
        assert api.get("/search", params=params).json()["results"] == []
        hit, = api.get("/search", params={**params, "include_catalog": True}).json()["results"]
        assert hit["metadata"]["version"] == "1"
        assert hit["match"] == "exact_name"
        ctx = api.get("/context/full", params={"root": str(tmp_path), "id": hit["id"]}).json()
        assert ctx["definition"]["name"] == "Pay Invoice"
        assert api.get("/search", params={"q": "Payer", "include_catalog": True}).status_code == 422


def test_catalog_duplicate_json_keys_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        from_json(write(tmp_path / "bad.json", '{"name":"Alpha","name":"Beta"}'))


def test_pins_in_project_toml_and_localized_teardown(tmp_path, monkeypatch):
    cfg = write(tmp_path / "rf-rag.toml", '[catalog]\npath="catalog"\nversions={Invoice="1"}\n')
    monkeypatch.setenv("RF_RAG_CONFIG", str(cfg))
    monkeypatch.delenv("RF_RAG_CATALOG_DIR", raising=False)
    config = Settings()
    assert config.catalog_dir == tmp_path / "catalog"
    save(config.catalog_dir, from_json(export(tmp_path / "lib.json")))
    write(tmp_path / "suite.robot", "Language: fr\n*** Paramètres ***\nBibliothèque    Invoice\n"
          "*** Cas de test ***\nPaiement\n    [Démontage]    Pay Invoice    4\n")
    graph = workspace(tmp_path, config)
    edge, = graph.summary()["edges"]
    assert edge["role"] == "teardown" and edge["status"] == "resolved"


def test_library_alias_is_scoped_to_its_import(tmp_path):
    lib = from_json(export(tmp_path / "lib.json"))
    write(tmp_path / "invoice.robot", "*** Settings ***\nLibrary    Invoice    AS    Sales\n"
          "*** Test Cases ***\nOne\n    Sales.Pay Invoice    22\n")
    write(tmp_path / "other.robot", "*** Test Cases ***\nTwo\n    Sales.Pay Invoice    22\n")
    graph = analyze(tmp_path, [lib])
    node = next(n for n in graph.nodes.values() if n["kind"] == "library")
    assert [t["test"]["name"] for t in graph.context(node["id"])["tests"]] == ["One"]
