"""Static project statistics and bounded, navigable Mermaid neighborhoods."""
from collections import Counter, defaultdict, deque
import re

from rf_rag.analysis.graph import _id


def statistics(graph):
    nodes = graph.nodes
    kinds = Counter(node["kind"] for node in nodes.values())
    counts = Counter(e["status"] for edges in graph.edges.values() for e in edges)
    usage = {key: len(rows) for key, rows in graph.reverse.items()}
    ranked = sorted(usage, key=lambda key: (-usage[key], nodes[key]["name"].casefold(), key))
    sites = sum(counts.values())
    libraries = []
    for lib in graph.catalog_versions:
        entries = graph.entries_for(lib)
        used = [key for key in entries if key in usage]
        info = graph.catalog_info(lib)
        libraries.append({**info, "used": len(used), "calls": sum(usage[k] for k in used),
                          "definitions": sorted(used, key=lambda k: -usage[k])})
    kinds["library"] += len(graph.archived)
    local = sum(n["kind"] not in ("library", "testcase") for n in nodes.values())
    per_project = []
    for project, g in getattr(graph, "graphs", {}).items():
        per_project.append(dict(project=project, label=graph.projects[project], tests=len(g.parents),
                                suites=len(g.suites), total_keywords=len(g.nodes) - len(g.parents),
                                catalog_keywords=sum(len(lib.keywords) for lib in g.catalogs)))
    return dict(
        by_project=per_project,
        guides=len({row["guide_id"] for row in graph.guides.values()}), sections=len(graph.guides),
        total_keywords=local + kinds["library"], projects=len(getattr(graph, "projects", ())) or 1,
        tests=kinds["testcase"], local_keywords=local,
        catalog_keywords=kinds["library"], snapshots=len(libraries),
        inactive_keywords=sum(lib["keywords"] for lib in libraries if lib.get("active") is False),
        translations=sum(len(n["translations"]) for n in (*nodes.values(), *graph.archived.values())),
        suites=len(graph.metadata.robot_suites), resources=len(graph.metadata.resource_files),
        python_libraries=len(graph.metadata.python_libraries), scenarios=len(graph.scenarios),
        bdd_tests=len(graph.bdd_tests),
        libraries=libraries, sites=sites, resolved=counts["resolved"], ambiguous=counts["ambiguous"],
        dynamic=counts["dynamic"], unresolved=counts["unresolved"], imports_pending=len(graph.issues),
        distinct_links=sum(len({e["target"] for e in edges if e["target"]})
                           for edges in graph.edges.values()),
        top=[dict(id=k, calls=usage[k]) for k in ranked[:10]],
        unreferenced=[k for k in graph.steps if k not in usage and nodes[k]["kind"] != "testcase"],
    )


def _label(node):
    # Only a small alphabet reaches Mermaid. Full names remain available in the inspector.
    text = re.sub(r"[^\w .:/+-]", " ", node["name"])
    text = " ".join(text.split()) or node["kind"]
    if len(text) > 46:
        text = text[:43] + "..."
    parent = re.sub(r"[^\w .:/+-]", " ", node["parent"] or "")[:24]
    return (text + " · " + parent).strip(" ·")


def project_node(project, label):
    name = label.replace("\\", "/").rstrip("/").split("/")[-1] or label
    return dict(id=_id("project", project), name=name, kind="project", source=label,
                line=None, parent="", version=None, project=project)


def neighborhood(graph, focus, depth=2, direction="both", limit=60, *, projects=None):
    """Traverse each direction independently, never invent a target for an unresolved call."""
    roots = {k: project_node(k, label) for k, label in (projects or {}).items()}
    projects_by_id = {node["id"]: node for node in roots.values()}
    parents = dict(graph.parents)
    children = defaultdict(list)
    default_project = next(iter(roots), None)
    for suite, row in graph.suites.items():
        project = row.get("project", default_project)
        if project in roots:
            parent = roots[project]["id"]
            parents[suite] = parent
            children[parent].append(suite)
    if (focus in graph.guides or not (graph.definition(focus) or focus in projects_by_id)
            or depth not in (1, 2, 3, 4) or direction not in ("both", "in", "out")):
        raise ValueError("Invalid graph selection.")
    ids = {focus: "n0"}
    groups = defaultdict(list)
    truncated = False
    for incoming in (True, False):
        if direction != "both" and direction != ("in" if incoming else "out"):
            continue
        queue = deque([(focus, 0)])
        seen = {focus}
        while queue:
            current, distance = queue.popleft()
            if distance == depth:
                continue
            if current == focus or (roots and current in graph.suites):
                if incoming:
                    members = [parents[current]] if current in parents else []
                else:
                    members = children.get(current, graph.members.get(current, ()))
                for other in members:
                    if len(ids) >= limit:
                        truncated = True
                        break
                    ids[other] = f"n{len(ids)}"
                    seen.add(other)
                    if not incoming:
                        queue.append((other, distance + 1))
            edges = graph.reverse if incoming else graph.edges
            for edge in edges.get(current, ()):
                other = edge["caller"] if incoming else edge["target"]
                if not other or other in seen:
                    continue
                if other not in ids and len(ids) >= limit:
                    truncated = True
                    continue
                ids.setdefault(other, f"n{len(ids)}")
                seen.add(other)
                queue.append((other, distance + 1))
    # Containment is context, not a call. Include ancestors of the tests reached
    # without using a common suite to walk into unrelated tests.
    if roots and direction != "out":
        for ident in list(ids):
            parent = parents.get(ident)
            while parent:
                if parent not in ids and len(ids) >= limit:
                    truncated = True
                    break
                ids.setdefault(parent, f"n{len(ids)}")
                parent = parents.get(parent)
    for caller in ids:
        for edge in graph.edges.get(caller, ()):
            if edge["target"] in ids:
                site = {field: edge[field] for field in ("name", "line", "role", "arity")}
                if edge.get("bdd"):
                    site["prefix"] = edge["prefix"]
                groups[caller, edge["target"]].append(site)
    lines = ["flowchart LR",
             "  classDef project fill:#eef2f6,color:#172c42,stroke:#334e68,stroke-width:2px",
             "  classDef suite fill:#f4efff,color:#463072,stroke:#8055b8,stroke-width:2px",
             "  classDef test fill:#e8effb,color:#224777,stroke:#3166b8,stroke-width:2px",
             "  classDef catalog fill:#e3f5ef,color:#09574e,stroke:#00816d,stroke-width:2px",
             "  classDef local fill:#fffaef,color:#573a13,stroke:#b36816,stroke-width:2px"]
    nodes = []
    for ident, key in ids.items():
        node = graph.definition(ident) or projects_by_id[ident]
        style = {"testcase": "test", "library": "catalog", "project": "project",
                 "suite": "suite"}.get(node["kind"], "local")
        lines.append(f'  {key}["{_label(node)}"]:::{style}')
        if ident == focus:
            lines.append(f"  style {key} stroke-width:5px")
        nodes.append(dict(key=key, id=ident, kind=node["kind"]))
        if ident in projects_by_id:
            nodes[-1]["definition"] = node
    links = []
    for (caller, target), sites in groups.items():
        key = f"e{len(links)}"
        label = f"|{len(sites)}|" if len(sites) > 1 else ""
        lines.append(f"  {ids[caller]} {key}@-->{label} {ids[target]}")
        links.append(dict(key=key, caller=caller, target=target, sites=sites))
    for target in ids:
        suite = parents.get(target)
        if suite in ids:
            key = f"e{len(links)}"
            lines.append(f"  {ids[suite]} {key}@-.-> {ids[target]}")
            links.append(dict(key=key, caller=suite, target=target, kind="contains", sites=[]))
    return dict(focus=focus, nodes=nodes, links=links, truncated=truncated,
                mermaid="\n".join(lines) + "\n")
