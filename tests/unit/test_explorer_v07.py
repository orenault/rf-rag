"""Offline checks for the Python, terminal and loopback web entry points."""
import asyncio
import json
import subprocess
import sys
from threading import Event, Thread

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from rf_rag import open_workspace
from rf_rag.api.server import create_app
from rf_rag.cli.browser import Browser
from rf_rag.cli.main import cli
from rf_rag.config.settings import Settings, settings
from rf_rag.web.app import create_web

ORIGIN = "http://127.0.0.1:8767"


def web(tmp_path, stop=None):
    config = Settings(catalog_dir=tmp_path / "store")
    return TestClient(create_web(tmp_path, config, demo=True, stop=stop), base_url=ORIGIN)


def headers(api):
    session = api.get("/api/workspace?compact=true").json()["stop_token"]
    return {"origin": ORIGIN, "x-rf-rag": "1", "x-rf-rag-session": session}


def test_python_direct_without_http():
    code = """
import sys
from rf_rag import open_workspace
w = open_workspace(demo=True)
item = w.search('Complete Checkout')['items'][0]
assert w.context(item['id'])['calls']
assert w.diagram(item['id'])['links']
assert w.statistics()['tests'] == 4
assert not {'fastapi', 'uvicorn', 'chromadb', 'robot'}.intersection(sys.modules)
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr.decode()


def test_exact_translated_names_filter_and_version():
    w = open_workspace(demo=True)
    found = w.search("verifier_le_stock", library="ordertools")
    assert found["items"][0]["name"] == "Check Stock"
    assert found["items"][0]["alias"] == "Vérifier le stock"
    assert w.search("checkout", kind="testcase")["total"] > 0
    assert w.search("Check Stock", kind="local")["total"] == 0
    assert w.search("validated order", kind="library")["items"][0]["name"] == "Submit Order"
    assert not w.search("stock", library="Other")["items"]
    with pytest.raises(ValueError):
        w.search(limit=51)
    with pytest.raises(ValueError):
        w.context("missing")


def test_large_workspace_pages(tmp_path):
    for i in range(15):
        kw = "".join(f"Action {i:02} {j:03}\n    Log    test\n" for j in range(200))
        (tmp_path / f"lib{i}.resource").write_text("*** Keywords ***\n" + kw, encoding="utf-8")
    tests = "".join(f"Case {i:03}\n    Action 00 000\n" for i in range(300))
    (tmp_path / "suite.robot").write_text(
        "*** Settings ***\nResource    lib0.resource\n*** Test Cases ***\n" + tests, encoding="utf-8")
    cfg = Settings(catalog_dir=tmp_path / "store")
    with TestClient(create_web(tmp_path, cfg), base_url=ORIGIN) as api:
        overview = api.get("/api/workspace?compact=true").json()
        assert overview["local"] == 3000 and overview["tests"] == 300
        assert "edges" not in overview and "documentation" not in overview["nodes"][0]
        first = api.get("/api/definitions").json()
        assert first["total"] == 3300 and len(first["items"]) == 30
        assert first["items"][0]["usages"] == 300
        second = api.get("/api/definitions?offset=30").json()
        assert not {r["id"] for r in first["items"]}.intersection(r["id"] for r in second["items"])
        assert api.get("/api/definitions?kind=testcase&offset=299").json()["total"] == 300
        assert api.get("/api/definitions?q=Action_14_199&limit=8").json()["total"] == 1
        assert len(api.get("/api/sites?status=resolved").json()["items"]) == 30
        assert api.get("/api/definitions?limit=51").status_code == 422
        assert api.get("/api/definitions?offset=-1").status_code == 422
        assert api.get("/api/definitions?project=unknown").status_code == 404


def test_fifteen_libraries_with_homonymous_keywords(tmp_path):
    from rf_rag.analysis.catalog import from_json, save

    store = tmp_path / "store"
    for i in range(15):
        file = tmp_path / f"lib{i}.json"
        file.write_text(json.dumps({"name": f"Tools{i}", "version": "1.0", "keywords": [
            {"name": f"Action {j:03}", "args": [], "doc": "Run an action"} for j in range(200)
        ]}), encoding="utf-8")
        save(store, from_json(file))
    w = open_workspace(tmp_path, config=Settings(catalog_dir=store))
    assert len(w.libraries) == 15
    assert w.search(kind="library")["total"] == 3000
    assert w.search("Action 199")["total"] == 15
    result = w.search("Action 199", library="Tools14")
    assert result["total"] == 1 and result["items"][0]["parent"] == "Tools14"


def test_stop_is_opt_in_and_only_on_the_web_instance(tmp_path):
    with web(tmp_path) as embedded, TestClient(create_app()) as api:
        assert "stop_token" not in embedded.get("/api/workspace?compact=true").json()
        assert embedded.post("/api/stop").status_code == 404
        assert api.post("/api/stop").status_code == 404
        assert api.get("/ping").status_code == 200
    stopped = []
    with web(tmp_path, lambda: stopped.append(True)) as client:
        h = headers(client)
        assert client.get("/api/stop").status_code == 405
        for changes in ({"origin": "http://localhost:8767"}, {"x-rf-rag": "0"},
                        {"sec-fetch-site": "cross-site"}, {"x-rf-rag-session": "bad"}):
            assert client.post("/api/stop", headers={**h, **changes}, json={}).status_code == 403
        assert client.post("/api/stop", headers=h).status_code == 403
        assert stopped == []
        assert client.post("/api/stop", headers=h, json={}).status_code == 204
        assert client.post("/api/stop", headers=h, json={}).status_code == 409
        assert stopped == [True]
    with web(tmp_path, lambda: stopped.append(False)) as fresh:
        assert fresh.post("/api/stop", headers=h, json={}).status_code == 403
        assert stopped == [True]


def test_import_blocks_shutdown(tmp_path, monkeypatch):
    from rf_rag.web.sources import Projects

    entered, finish = Event(), Event()

    def preview(*args):
        entered.set()
        assert finish.wait(5)
        return {}

    monkeypatch.setattr(Projects, "preview", preview)
    with web(tmp_path, lambda: None) as client:
        h = headers(client)
        body = {"kind": "project", "source": "local", "files": [{"name": "a.robot", "data": "YWJj"}]}
        task = Thread(target=client.post, args=("/api/import/preview",), kwargs={"headers": h, "json": body})
        task.start()
        try:
            assert entered.wait(4)
            assert client.post("/api/stop", headers=h, json={}).status_code == 409
        finally:
            finish.set()
            task.join(timeout=5)
        assert client.post("/api/stop", headers=h, json={}).status_code == 204


def test_cli_headless():
    result = CliRunner().invoke(cli, ["browse", "--demo", "--json", "--query", "Check Stock", "--limit", "1"])
    assert result.exit_code == 0, result.output
    page = json.loads(result.output)
    assert page["items"][0]["name"] == "Check Stock"
    assert page["total"] > len(page["items"])


def test_terminal_filter_paging_and_open(monkeypatch):
    monkeypatch.setattr(settings, "language", "fr")
    with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
        browser = Browser(open_workspace(demo=True))

        async def interact():
            for keys, expected in (
                ("\x1b[6~", lambda: browser.offset == 10),
                ("Complete checkout", lambda: browser.page["total"] == 1),
                ("\r", lambda: browser.detail and "Appels" in browser.info.text),
                ("\x1b", lambda: not browser.detail),
                ("\x1bOQ", lambda: browser.kind == "local"),
            ):
                pipe.send_text(keys)
                async with asyncio.timeout(3):
                    while not expected():
                        await asyncio.sleep(.01)
            pipe.send_text("\x03")

        async def run():
            async with asyncio.TaskGroup() as group:
                group.create_task(browser.app.run_async(set_exception_handler=False))
                group.create_task(interact())

        asyncio.run(asyncio.wait_for(run(), 10))
