"""RF source languages are independent of CLI display language and installed packages."""
import pytest

from rf_rag import open_workspace
from rf_rag.config.settings import Settings
from rf_rag.parser.locales import _reference


@pytest.mark.parametrize("code", sorted(_reference()))
def test_every_rf_language_with_localized_headers_imports_and_prefixes(tmp_path, code):
    spec = _reference()[code]
    headers = {v: k for k, v in spec["headers"].items()}
    settings = {v: k for k, v in spec["settings"].items()}
    cases = headers.get("Test Cases", "Test Cases")
    keywords = headers.get("Keywords", "Keywords")
    imports = headers.get("Settings", "Settings")
    resource = settings.get("Resource", "Resource")
    prefix_rows = [(p, phase) for phase, values in spec["prefixes"].items() for p in values]
    steps = "".join(f"    {p} Check\n" for p, _ in prefix_rows)
    (tmp_path / "suite.robot").write_text(
        f"Language: {spec['name']}\n*** {imports} ***\n{resource}    steps.resource\n"
        f"*** {cases} ***\nExample\n{steps}    Given Check\n", encoding="utf-8")
    (tmp_path / "steps.resource").write_text(
        f"Language: {code}\n*** {keywords} ***\nCheck\n    Log    OK\n", encoding="utf-8")
    explorer = open_workspace(tmp_path, config=Settings(catalog_dir=tmp_path / "store"))
    test, = explorer.overview()["bdd_tests"]
    assert [(s["prefix"], s["phase"]) for s in test["steps"][:-1]] == prefix_rows
    assert test["steps"][-1]["language"] == "en"
    assert all(s["language"] == code for s in test["steps"][:-1])
    assert all(s["status"] == "resolved" for s in test["steps"])
    assert {explorer.graph.nodes[s["target"]]["source"] for s in test["steps"]} == {"steps.resource"}


def test_overlapping_french_prefixes_and_multilingual_template(tmp_path):
    (tmp_path / "suite.robot").write_text(
        "Language: fr\nLanguage: zh-CN\n*** Paramètres ***\nRessource    action.resource\n"
        "*** Cas de test ***\nEssai\n    [Modèle]    Vérifier\n    a\n    b\n",
        encoding="utf-8")
    (tmp_path / "action.resource").write_text(
        "*** Keywords ***\nVérifier\n    [Arguments]    ${x}\n    Étant donné que Client prêt\n"
        "    Lorsque Client prêt\n    那么 Client prêt\n    Et que Client prêt\n    Mais qu' Client prêt\n"
        "    Étant donné que Profil actif\nClient prêt\n    Log    test\nque Profil actif\n    Log    ok\n",
        encoding="utf-8")
    e = open_workspace(tmp_path, config=Settings(catalog_dir=tmp_path / "store"))
    row, = e.evidence(kind="testcase")["items"]
    test = row["bdd"]
    assert test["template"]["lines"] == [8, 9]
    assert [s["phase"] for s in test["steps"]] == ["given", "when", "then", "and", "but", "given"]
    assert [s["prefix"] for s in test["steps"]] == [
        "Étant donné que", "Lorsque", "那么", "Et que", "Mais qu'", "Étant donné"]
    assert all(s["status"] == "resolved" for s in test["steps"])


def test_configured_language_without_declaration_does_not_follow_ui_or_execute_modules(tmp_path):
    (tmp_path / "foreign.py").write_text("raise AssertionError('Do not execute the language file')", encoding="utf-8")
    (tmp_path / "suite.robot").write_text(
        "Language: foreign.py\n# Language: fr\n*** Test Cases ***\nExample\n"
        "    Quand Check\n    Given Check\n    Whenish Check\n*** Keywords ***\nCheck\n    Log    OK\n",
        encoding="utf-8")
    config = Settings(language="fr", catalog_dir=tmp_path / "store", robot_languages=())
    e = open_workspace(tmp_path, config=config)
    test, = e.overview()["bdd_tests"]
    assert [s["name"] for s in test["steps"]] == ["Given Check"]
    e = open_workspace(tmp_path, config=Settings(catalog_dir=tmp_path / "store", robot_languages=["French"]))
    test, = e.overview()["bdd_tests"]
    assert [s["name"] for s in test["steps"]] == ["Quand Check", "Given Check"]
    assert all(s["status"] == "resolved" for s in test["steps"])
