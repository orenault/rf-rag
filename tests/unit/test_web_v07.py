"""Loopback web imports and graph interactions use no external services."""
from base64 import b64encode
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from click.testing import CliRunner
from fastapi.testclient import TestClient
import pytest

from rf_rag.analysis.catalog import Entry, load
from rf_rag.analysis.graph import analyze
from rf_rag.analysis.insights import neighborhood, statistics
from rf_rag.analysis.migration import check_call
from rf_rag.analysis.workspace import workspace
from rf_rag.cli.main import cli
from rf_rag.config.settings import Settings
from rf_rag.parser.keyword_body import Call
from rf_rag.web import app as web
from rf_rag.web import sources

DEMO = Path(web.__file__).parent / "demo"
BASE = "http://127.0.0.1:8767"
HEADERS = {"origin": BASE, "x-rf-rag": "1"}
SUITE = "*** Test Cases ***\nOne\n    Follow\n    Follow\n*** Keywords ***\nFollow\n    Log    hello\n"


def file(name, text):
    raw = text.encode() if isinstance(text, str) else text
    return dict(name=name, data=b64encode(raw).decode())


def archive(files):
    out = BytesIO()
    with ZipFile(out, "w") as z:
        for name, text in files.items():
            # Keep the raw member name: Windows normalizes backslashes in ZipInfo.
            member = ZipInfo(name)
            member.filename = name
            z.writestr(member, text)
    return out.getvalue()


def client(tmp_path, demo=True):
    return TestClient(web.create_web(tmp_path, Settings(catalog_dir=tmp_path / "store"), demo=demo),
                      base_url=BASE)


def post(api, body, action="preview", project="base"):
    return api.post(f"/api/import/{action}?project={project}", json=body, headers=HEADERS)


def test_statistics_and_navigation(tmp_path):
    with client(tmp_path) as api:
        summary = api.get("/api/workspace").json()
        stats = api.get("/api/stats").json()
        assert (stats["tests"], stats["local_keywords"], stats["catalog_keywords"]) == (4, 2, 10)
        assert (stats["resolved"], stats["sites"], stats["distinct_links"]) == (11, 11, 11)
        assert [lib["calls"] for lib in stats["libraries"]] == [8, 0]
        focus = next(n["id"] for n in summary["nodes"] if n["name"] == "Complete checkout")
        route = f"/api/graph/{focus}"
        diagram = api.get(route).json()
        assert len(diagram["nodes"]) == 6 and len(diagram["links"]) == 5
        assert diagram["mermaid"].startswith("flowchart LR\n")
        assert "e0@-->" in diagram["mermaid"]
        assert len(api.get(route + "?direction=in").json()["links"]) == 2
        assert len(api.get(route + "?direction=out").json()["links"]) == 3
        assert api.get(route + "?depth=5").status_code == 422
        assert api.get("/api/graph/missing").status_code == 404
        bundle = api.get("/assets/mermaid.min.js")
        assert bundle.status_code == 200
        assert sha256(bundle.content).hexdigest() == "581ed7d74bd9048d0e3a91363927d72ef22942d7722546b27f7cc29e35390eb8"
        assert "Statistiques" in api.get("/assets/messages.json").text
        assert "unsafe-eval" not in api.get("/").headers["content-security-policy"]


def test_cycle_grouped_sites_and_no_mermaid_injection(tmp_path):
    (tmp_path / "suite.robot").write_text(
        "*** Keywords ***\nAlpha\n    Beta\n    Beta\n    ${dynamic}\nBeta\n    Alpha\n"
        'X" ]; click n0 "https://example.org"\n    Alpha\n', encoding="utf-8")
    graph = analyze(tmp_path, [])
    stats = statistics(graph)
    assert (stats["sites"], stats["distinct_links"], stats["dynamic"]) == (5, 3, 1)
    focus = next(k for k, n in graph.nodes.items() if n["name"] == "Alpha")
    view = neighborhood(graph, focus, depth=4)
    assert len(view["nodes"]) == 3 and len(view["links"]) == 3
    assert len(view["links"][0]["sites"]) == 2
    assert "-->|2|" in view["mermaid"]
    assert '"];' not in view["mermaid"] and 'click n0 "' not in view["mermaid"]
    assert neighborhood(graph, focus, limit=1)["truncated"]


def test_local_source_is_isolated_and_not_executed(tmp_path):
    with client(tmp_path) as api:
        response = post(api, dict(kind="project", source="local", files=[
            file("folder/example.robot", SUITE), file("folder/login.feature", "Feature: Login\nScenario: One"),
            file("folder/lib.py", "raise RuntimeError('not executed')\n@library\nclass Tools:\n    def my_kw(self): pass\n")
        ]))
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["stats"]["python_libraries"] == result["stats"]["scenarios"] == 1
        assert api.get("/api/stats").json()["tests"] == 4
        cmd = {"token": result["token"]}
        project = post(api, cmd, "confirm").json()["project"]
        assert post(api, cmd, "confirm").status_code == 409
        assert api.get("/api/stats?project=" + project).json()["tests"] == 1
        assert api.get("/api/stats").json()["tests"] == 4
        assert api.get("/api/stats?project=../../outside").status_code == 404
        doctor = api.get("/api/doctor?project=" + project).json()["checks"]
        assert any(c.get("caller") and "example.robot:7" in c["detail"] for c in doctor)
        assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("host,root,expected", [
    ("github", "https://github.com/acme/ui.git", "https://github.com/acme/ui/archive/refs/tags/v1.zip"),
    ("gitlab", "https://gitlab.com/group/sub/ui", "https://gitlab.com/group/sub/ui/-/archive/v1/ui-v1.zip"),
])
def test_public_repository(monkeypatch, tmp_path, host, root, expected):
    calls = []

    def fake(url, **kwargs):
        calls.append(url)
        return archive({"ui-v1/tests/suite.robot": SUITE, "ui-v1/README.md": "# UI"})

    monkeypatch.setattr(sources, "download", fake)
    with client(tmp_path) as api:
        result = post(api, dict(kind="project", source=host, url=root, ref="v1", ref_type="tag"))
        assert result.status_code == 200 and result.json()["stats"]["tests"] == 1
        post(api, {"token": result.json()["token"]}, "confirm")
        assert calls == [expected]


@pytest.mark.parametrize("source,url,meta,branch,archive_url", [
    ("github", "https://github.com/michaustriaqa/test-robotframework",
     "https://api.github.com/repos/michaustriaqa/test-robotframework", "master",
     "https://github.com/michaustriaqa/test-robotframework/archive/refs/heads/master.zip"),
    ("gitlab", "https://gitlab.com/group/sub/ui.git",
     "https://gitlab.com/api/v4/projects/group%2Fsub%2Fui", "release/qa",
     "https://gitlab.com/group/sub/ui/-/archive/release/qa/ui-release-qa.zip"),
])
def test_default_branch_and_confirm_without_second_download(tmp_path, monkeypatch, source, url, meta, branch, archive_url):
    calls = []

    def fake(address, **kwargs):
        calls.append(address)
        if address == meta:
            assert kwargs["require_suffix"] is False
            return json.dumps({"default_branch": branch}).encode()
        assert address == archive_url
        return archive({
            "project/tests/api/booking_api.robot": "*** Settings ***\nResource    ../../resources/shared.resource\n"
                                                  "*** Test Cases ***\nExample\n    Follow\n",
            "project/resources/shared.resource": "*** Keywords ***\nFollow\n    Log    hello\n",
            "project/README.md": "# Project",
        })

    monkeypatch.setattr(sources, "download", fake)
    with client(tmp_path, False) as api:
        result = post(api, dict(kind="project", source=source, url=url))
        assert result.status_code == 200
        preview = result.json()
        assert preview["label"] == f"{url} · {branch}"
        assert preview["stats"]["tests"] == preview["stats"]["resources"] == 1
        assert post(api, {"token": preview["token"]}, "confirm").status_code == 200
        assert calls == [meta, archive_url]


def test_empty_branch_for_libdoc(tmp_path, monkeypatch):
    def fetch(url, **kwargs):
        if url == "https://api.github.com/repos/acme/tools":
            return b'{"default_branch":"stable"}'
        assert url == "https://raw.githubusercontent.com/acme/tools/stable/docs/keywords.json"
        return (DEMO / "orders-1.json").read_bytes()

    monkeypatch.setattr(sources, "download", fetch)
    with client(tmp_path, False) as api:
        result = post(api, dict(source="github", kind="catalog", url="https://github.com/acme/tools",
                                ref="", file_path="docs/keywords.json"))
        assert result.json()["catalog"]["keywords"] == 5


@pytest.mark.parametrize("contents,code", [
    (None, "refNotFound"),
    ({"repo/README.md": "documentation only"}, "emptyRef"),
    ({"repo/requirements.txt": "robotframework==7.5.1"}, "emptyRef"),
])
def test_explicit_reference_is_not_replaced(tmp_path, monkeypatch, contents, code):
    def fake(url, **kwargs):
        assert url == "https://github.com/acme/ui/archive/refs/heads/main.zip"
        if contents is None:
            raise sources.RemoteNotFound("Remote server returned HTTP 404.")
        return archive(contents)

    monkeypatch.setattr(sources, "download", fake)
    with client(tmp_path) as api:
        result = post(api, dict(kind="project", source="github", url="https://github.com/acme/ui", ref="main"))
        assert result.status_code == 422
        assert result.json()["code"] == code and result.json()["ref"] == "main"
        assert "token" not in result.json()


@pytest.mark.parametrize("metadata", [b"{}", b"null", b"not-json", b'{"default_branch":"../unsafe"}',
                                      b'{"default_branch":"https://example.com/other"}'])
def test_invalid_default_never_downloads_archive(tmp_path, monkeypatch, metadata):
    def fake(url, **kwargs):
        assert url == "https://api.github.com/repos/acme/ui"
        return metadata

    monkeypatch.setattr(sources, "download", fake)
    with client(tmp_path) as api:
        result = post(api, dict(kind="project", source="github", url="https://github.com/acme/ui"))
        assert result.status_code == 422 and "token" not in result.json()


@pytest.mark.parametrize("ref_type", ["tag", "commit"])
def test_empty_explicit_ref_never_guesses(tmp_path, monkeypatch, ref_type):
    monkeypatch.setattr(sources, "download", lambda *a, **k: pytest.fail("unexpected download"))
    with client(tmp_path) as api:
        result = post(api, dict(kind="project", source="github", url="https://github.com/acme/ui",
                                ref_type=ref_type, ref=""))
        assert result.status_code == 422


@pytest.mark.parametrize("host,expected", [
    ("github", "https://raw.githubusercontent.com/acme/tools/main/docs/keywords.json"),
    ("gitlab", "https://gitlab.com/acme/tools/-/raw/main/docs/keywords.json"),
])
def test_repository_libdoc(monkeypatch, tmp_path, host, expected):
    def fetch(url, **kwargs):
        assert url == expected
        return (DEMO / "orders-1.json").read_bytes()

    monkeypatch.setattr(sources, "download", fetch)
    with client(tmp_path, False) as api:
        result = post(api, dict(source=host, kind="catalog", url=f"https://{host}.com/acme/tools",
                                ref="main", file_path="docs/keywords.json"))
        assert result.json()["catalog"]["keywords"] == 5
        assert not (tmp_path / "store").exists()


def test_catalog_confirm_translation_persist_and_pin(tmp_path):
    (tmp_path / "fr.robot").write_bytes((DEMO / "boutique.robot").read_bytes())
    with client(tmp_path, False) as api:
        body = dict(kind="catalog", source="local", files=[file("one.json", (DEMO / "orders-1.json").read_bytes())],
                    translations=[dict(language="fr", version="3", file=file("fr.json", (DEMO / "fr.json").read_bytes()))])
        result = post(api, body).json()
        assert result["stats"]["resolved"] == 2 and result["catalog"]["languages"] == ["fr@3"]
        assert not (tmp_path / "store").exists()
        assert post(api, {"token": result["token"], "persist": True}, "confirm").status_code == 200
        assert load(tmp_path / "store")[0].version == "1.0"
        assert post(api, body).status_code == 422
        body["files"] = [file("two.json", (DEMO / "orders-2.json").read_bytes())]
        result = post(api, body).json()
        assert post(api, {"token": result["token"]}, "confirm").status_code == 200
        assert api.get("/api/workspace").json()["versions"]["ordertools"] == "1.0"
        assert len(load(tmp_path / "store")) == 1


@pytest.mark.parametrize("path", ["../x.robot", "C:/bad.robot", "sub\\bad.robot", "/abs.robot", "NUL.robot"])
def test_bad_files_and_archives(tmp_path, path):
    with client(tmp_path) as api:
        raw = archive({path: SUITE})
        with ZipFile(BytesIO(raw)) as z:
            assert z.infolist()[0].orig_filename == path
        for f in (file(path, SUITE), file("bad.zip", raw)):
            assert post(api, dict(kind="project", source="local", files=[f])).status_code == 422
        assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("url", ["http://github.com/a/b", "https://gitlab.com/a/b", "https://127.0.0.1/a/b",
                                 "https://user:token@github.com/a/b", "https://github.com/a/b?token=abc"])
def test_reject_remote_without_download(monkeypatch, tmp_path, url):
    monkeypatch.setattr(sources, "download", lambda *args, **kwargs: pytest.fail("Unexpected download"))
    with client(tmp_path) as api:
        assert post(api, dict(kind="project", source="github", ref="main", url=url)).status_code == 422


def test_import_requires_origin_and_explicit_json(tmp_path, monkeypatch):
    with client(tmp_path) as api:
        payload = dict(kind="project", source="local", files=[file("a.robot", SUITE)])
        for headers in ({}, {"origin": BASE}, {**HEADERS, "origin": "http://localhost:8767"},
                        {**HEADERS, "sec-fetch-site": "cross-site"}):
            assert api.post("/api/import/preview", json=payload, headers=headers).status_code == 403
        assert post(api, {**payload, "root": "C:/secret"}).status_code == 422
        monkeypatch.setattr(web, "MAX_BODY", 32)
        assert post(api, payload).status_code == 413


@pytest.mark.parametrize("signature,values,status,reason", [
    (("id", "amount=0"), ("1",), "compatible", "compatible"),
    (("id", "amount"), ("1",), "breaking", "missing_argument"),
    (("id", "amount"), ("1", "@{values}"), "review", "manual"),
    (("id", "*", "amount"), ("1", "amount=100"), "compatible", "compatible"),
    (("id",), ("1", "2"), "breaking", "too_many_arguments"),
    (("id",), ("id=1", "id=2"), "review", "manual"),
])
def test_static_compatibility(signature, values, status, reason):
    before = Entry(name="Pay", args=("id", "*args", "**kwargs"))
    target = Entry(name="Pay", args=signature)
    assert check_call(before, target, Call("Pay", 1, values)) == (status, reason)


def test_migration_reports_distinguish_calls_from_tests():
    runner = CliRunner()
    cmd = ["catalog", "diff", "OrderTools", "1.0", "2.0", "--demo"]
    result = runner.invoke(cli, cmd + ["--fail-on-breaking"])
    assert result.exit_code == 2
    report = json.loads(result.output)
    assert len(report["tests"]) == 4 and report["breaking"] == 3
    rows = list(csv.DictReader(StringIO(runner.invoke(cli, cmd + ["--format", "csv"]).output)))
    assert [row["reason"] for row in rows] == ["missing_argument", "missing_argument", "removed"]
    assert "customer@example.org" not in result.output
    assert runner.invoke(cli, ["catalog", "diff", "OrderTools", "2.0", "1.0", "--demo",
                               "--fail-on-breaking"]).exit_code == 0
