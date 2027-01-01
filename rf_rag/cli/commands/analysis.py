"""Offline inspection commands. Only an explicit catalog import writes data."""
from functools import wraps
import json
from pathlib import Path
import threading
import webbrowser

import click
import uvicorn

from rf_rag.analysis.catalog import Bundle, from_spec, load, save, read_bundle, _read
from rf_rag.analysis.doctor import diagnose
from rf_rag.analysis.migration import as_csv
from rf_rag.analysis.workspace import workspace
from rf_rag.config.settings import Settings
from rf_rag.cli.client import get


def checked(fn):
    @wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except click.exceptions.Exit:
            raise
        except (ValueError, OSError, RuntimeError) as exc:
            raise click.ClickException(str(exc)) from exc
    return run


def emit(data):
    click.echo(json.dumps(data, ensure_ascii=False, indent=2, default=lambda obj: obj.model_dump()))


@click.group("catalog", help="Import and compare library snapshots without installing them.")
def catalog():
    pass


@catalog.command("import")
@click.argument("file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--version", help="Required for unversioned exports.")
@click.option("--translation", multiple=True, metavar="LANG:VERSION:FILE",
              help="Add a translation bundle. Repeat for additional languages.")
@checked
def import_catalog(file, version, translation):
    bundles = []
    for value in translation:
        parts = value.split(":", 2)
        if len(parts) != 3 or not all(parts):
            raise click.BadParameter("Use LANG:VERSION:FILE.", param_hint="--translation")
        bundles.append(Bundle(parts[0], parts[1], Path(parts[2])))
    if file.suffix.lower() == ".json" and _read(file)[0].get("format") == "rf-rag/catalog-v1":
        if version or bundles:
            raise ValueError("Choose a single Libdoc for an override or translation.")
        libs = read_bundle(file)
        for lib in libs:
            save(Settings().catalog_dir, lib)
        emit([lib.summary() for lib in libs])
        return
    lib = from_spec(file, version, tuple(bundles))
    save(Settings().catalog_dir, lib)
    emit(lib.summary())


@catalog.command("list")
@checked
def list_catalogs():
    emit([lib.summary() for lib in load(Settings().catalog_dir)])


@catalog.command("diff")
@click.argument("library")
@click.argument("old")
@click.argument("new")
@click.option("--root", default=".", type=click.Path(file_okay=False, path_type=Path))
@click.option("--demo", is_flag=True)
@click.option("--format", "output_format", type=click.Choice(["json", "csv"]), default="json")
@click.option("--fail-on-breaking", is_flag=True, help="Exit with code 2 for confirmed incompatible calls.")
@checked
def compare(library, old, new, root, demo, output_format, fail_on_breaking):
    graph = workspace(root, Settings(), demo=demo, versions={library: old})
    report = graph.impact(library, old, new)
    if output_format == "csv":
        click.echo(as_csv(report), nl=False)
    else:
        emit(report)
    if fail_on_breaking and report["breaking"]:
        raise click.exceptions.Exit(2)


@click.command("doctor", help="Check configuration, packages, models and workspace without modifying them.")
@click.option("--root", default=".", type=click.Path(file_okay=False, path_type=Path))
@click.option("--demo", is_flag=True)
@click.option("--json", "as_json", is_flag=True)
@click.option("--server", is_flag=True, help="Also request /ping on the configured loopback server.")
@click.option("--port", type=click.IntRange(1, 65535))
@checked
def doctor(root, demo, as_json, server, port):
    config = Settings()
    checks = diagnose(config, root, demo=demo)
    if server:
        try:
            if config.api_host not in {"localhost", "127.0.0.1", "::1"}:
                raise click.ClickException("Only a local API can be checked.")
            ping = get("/ping", port=port, timeout=3)
            if ping.get("name") != "rf-rag" or ping.get("status") != "ok":
                raise click.ClickException("Unexpected API response.")
            status = "ok" if ping.get("version") == config.version else "warning"
            checks.append(dict(check="API", status=status, detail=ping.get("version")))
        except click.ClickException as exc:
            checks.append(dict(check="API", status="error", detail=str(exc)))
    if as_json:
        emit({"checks": checks})
    else:
        for item in checks:
            click.echo("[{status:8}] {check}: {detail}".format(**item))
            if item.get("hint"):
                click.echo("           " + item["hint"])
    if any(item["status"] == "error" for item in checks):
        raise click.exceptions.Exit(1)


@click.command("web", help="Explore a local workspace and import sources on loopback. No API server required.")
@click.argument("root", required=False, type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--demo", is_flag=True, help="Use the packaged example instead of local data.")
@click.option("--port", type=click.IntRange(1, 65535), default=8767, show_default=True)
@click.option("--open/--no-open", "open_browser", default=True)
@click.option("--target-python", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Inspect this target venv, not the server's environment.")
@click.option("--allow-libdoc", multiple=True,
              help="Restrict explicit generation to a known name, standard, or NAME=PACKAGE. Repeat for more.")
@checked
def web(root, demo, port, open_browser, target_python, allow_libdoc):
    from rf_rag.web.app import create_web

    if demo and root:
        raise click.UsageError("Choose a workspace or --demo, not both.")

    def stop():
        server.should_exit = True

    from rf_rag.analysis.acquisition import allowlist
    if allow_libdoc and demo:
        raise click.UsageError("The demo does not run Libdoc.")
    allowlist(allow_libdoc)
    config = Settings(**({"target_python": target_python} if target_python else {}))
    app = create_web(root or Path.cwd(), config, demo=demo, stop=stop, allow_libdoc=allow_libdoc)
    url = f"http://127.0.0.1:{port}/"
    click.echo(url)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, ws="none"))
    if open_browser:
        import time

        def open_when_ready():
            for _ in range(100):
                if server.started:
                    webbrowser.open(url)
                    return
                time.sleep(0.1)

        threading.Thread(target=open_when_ready, daemon=True).start()
    server.run()
    if not server.started:
        raise click.ClickException(f"Cannot start web interface on {url}")
