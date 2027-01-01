"""Portable, explicit collection and project-level catalog management."""
import json
from pathlib import Path

import click

from rf_rag.analysis.capture import capture, interpreter
from rf_rag.analysis.catalog import save
from rf_rag.analysis.libraries import update
from rf_rag.analysis.profiles import PROFILES, profile_list
from rf_rag.analysis.workspace import workspace
from rf_rag.cli.commands.analysis import catalog, checked, emit
from rf_rag.config.settings import Settings

ROOT = click.Path(exists=True, file_okay=False, path_type=Path)


@catalog.command("profiles")
def profiles():
    """List RF library groups. A profile never installs a package."""
    emit(profile_list())


@catalog.command("discover")
@click.option("--root", type=ROOT, default=".")
@checked
def discover(root):
    """Report imports, exact pins, missing catalogs and unresolved dynamic sources."""
    graph = workspace(root, Settings())
    emit(dict(dependencies=graph.dependencies, catalogs=[lib.summary() for lib in graph.catalogs]))


@catalog.command("capture")
@click.option("--python", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--rf-version", help="Build a temporary uv environment with this exact RF version.")
@click.option("--package", multiple=True, help="Explicit NAME==VERSION in the temporary environment.")
@click.option("--library", multiple=True, help="Trusted library import name or absolute .py path.")
@click.option("--profile", multiple=True, type=click.Choice(list(PROFILES)))
@click.option("--standard", is_flag=True, help="Collect standard libraries except the remote service.")
@click.option("--root", type=ROOT, help="Read imports from this trusted workspace.")
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path),
              help="Write one portable JSON file instead of saving to the local catalog.")
@click.option("--trusted", is_flag=True, help="Allow Libdoc to import and initialize trusted code.")
@checked
def collect(python, rf_version, package, library, profile, standard, root, output, trusted):
    """Collect real signatures in a separate interpreter. No server or model required."""
    if not trusted:
        raise click.UsageError("Libdoc runs library code. Review the environment and sources, then use --trusted.")
    if output and output.exists():
        raise ValueError("Output already exists. Choose a new file.")
    if not any((standard, library, profile, root)):
        raise click.UsageError("Choose --standard, --root, --profile or --library.")
    names = list(library)
    for group in profile:
        if group != "standard":
            names.extend(PROFILES[group])
    with interpreter(python, rf_version, package) as exe:
        result = capture(exe, names, root=root, include_standard=standard or "standard" in profile)
    libs = result.pop("libraries")
    if output:
        payload = json.dumps({**result, "libraries": [lib.model_dump() for lib in libs]},
                             ensure_ascii=False, indent=2)
        with output.open("x", encoding="utf-8") as file:
            file.write(payload)
        result["output"] = str(output)
    else:
        directory = Settings().catalog_dir
        for lib in libs:
            save(directory, lib)
    emit({**result, "libraries": [lib.summary() for lib in libs]})
    if result["missing"]:
        raise click.exceptions.Exit(2)


@catalog.command("sync")
@click.option("--root", type=ROOT, default=".")
@click.option("--profile", type=click.Choice(list(PROFILES)))
@click.option("--version", help="Choose the RF version for the standard profile.")
@checked
def sync(root, profile, version):
    """Register a project and attach available exports, without executing libraries."""
    config = Settings()
    graph = workspace(root, config)
    if version and profile != "standard":
        raise click.UsageError("Use --version with --profile standard.")
    graph = update(graph, config.catalog_dir, "profile" if profile else "sync", profile or "", version)
    emit(dict(dependencies=graph.dependencies, catalogs=[c.summary() for c in graph.catalogs]))


@catalog.command("manage")
@click.argument("action", type=click.Choice(["hide", "show", "add", "remove", "purge"]))
@click.argument("library")
@click.option("--root", type=ROOT, default=".")
@click.option("--version")
@click.option("--confirm", is_flag=True, help="Confirm deletion of the saved version, not the package.")
@checked
def manage(action, library, root, version, confirm):
    """Change one project's library visibility, or purge a saved version."""
    if action == "purge" and not (confirm and version):
        raise click.UsageError("Purge requires both --version and --confirm.")
    config = Settings()
    graph = update(workspace(root, config), config.catalog_dir, action, library, version)
    emit(dict(action=action, library=library, version=version, dependencies=graph.dependencies))


@catalog.command("versions")
@click.argument("library")
@click.option("--package", help="Distribution name for a library outside the profiles.")
@click.option("--root", type=ROOT, default=".")
@click.option("--online", is_flag=True, help="Look up public versions, without running library code.")
@checked
def list_versions(library, package, root, online):
    from rf_rag.analysis.acquisition import versions
    graph = workspace(root, Settings())
    emit(versions(graph, "BuiltIn" if library == "standard" else library, package or "", online=online))


@catalog.command("fetch")
@click.argument("library")
@click.option("--version", required=True, help="Exact library version; for standard, the RF version.")
@click.option("--package", help="Distribution name for a library outside the profiles.")
@click.option("--root", type=ROOT, default=".")
@click.option("--python", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Use this trusted interpreter for a missing export, not the RF-RAG interpreter.")
@click.option("--rf-version", help="RF version for the temporary collector.")
@click.option("--local-file", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Trusted local .py library, never inferred from an imported repository.")
@click.option("--cache-only", is_flag=True, help="Store verified documentation without changing the project.")
@click.option("--trusted", is_flag=True, help="Allow Libdoc to import code if no passive export is available.")
@checked
def fetch_library(library, version, package, root, python, rf_version, local_file, trusted, cache_only):
    """Resolve and activate an exact version for this workspace. Never install into RF-RAG."""
    from rf_rag.analysis.acquisition import acquire, commit, exact, identity
    from rf_rag.index.url_source import DownloadError
    config = Settings()
    graph = workspace(root, config)
    exact(version)
    if (python or local_file or rf_version) and not trusted:
        raise click.UsageError("Generating Libdoc runs library code. Review it and use --trusted.")
    if local_file:
        if not python or local_file.suffix.lower() != ".py" or package or rf_version:
            raise click.UsageError("Use --local-file LIB.py --python PATH --trusted.")
        items = capture(python, [str(local_file.absolute())], local_version=version)["libraries"]
        if items[0].name.casefold() != library.casefold() or items[0].version != version:
            raise ValueError("The local Libdoc does not match the selected name and version.")
    else:
        if python and rf_version:
            raise click.UsageError("Select an existing Python or an isolated RF version, not both.")
        if trusted and not (python or rf_version):
            _, distribution = identity("BuiltIn" if library == "standard" else library, package or "")
            if graph.target.version(distribution) == version:
                python = config.target_python
        try:
            items = acquire(graph, library, version, package or "", trusted=trusted, python=python,
                            rf_version=rf_version)
        except DownloadError as exc:
            raise click.ClickException(str(exc)) from exc
        if not items:
            raise ValueError("No matching export. Use --trusted with a reviewed package or import a Libdoc.")
    if cache_only:
        for lib in items:
            save(config.catalog_dir, lib)
        emit(dict(libraries=[lib.summary() for lib in items], cache_only=True))
        return
    selected = commit(graph, config.catalog_dir, items, persist=True)
    emit(dict(libraries=[{**lib.summary(), "availability": selected.availability[lib.name.casefold(), lib.version]}
                         for lib in items]))
