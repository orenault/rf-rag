"""Static project statistics and bounded, navigable Mermaid neighborhoods."""
from collections import Counter, defaultdict, deque
import re

from rf_rag.analysis.graph import catalog_id


def statistics(graph):
    nodes = graph.nodes
    kinds = Counter(node["kind"] for node in nodes.values())
    counts = Counter(e["status"] for edges in graph.edges.values() for e in edges)
    usage = {key: len(rows) for key, rows in graph.reverse.items()}
    ranked = sorted(usage, key=lambda key: (-usage[key], nodes[key]["name"].casefold(), key))
    sites = sum(counts.values())
    libraries = []
    for lib in graph.catalogs:
        entries = [catalog_id(lib, kw.key) for kw in lib.keywords]
        used = [key for key in entries if key in usage]
        libraries.append({**lib.summary(), "used": len(used), "calls": sum(usage[k] for k in used),
                          "definitions": sorted(used, key=lambda k: -usage[k])})
    return dict(
        tests=kinds["testcase"], local_keywords=len(graph.steps) - kinds["testcase"],
        catalog_keywords=kinds["library"], snapshots=len(libraries),
        translations=sum(len(n["translations"]) for n in nodes.values()),
        suites=len(graph.metadata.robot_suites), resources=len(graph.metadata.resource_files),
        python_libraries=len(graph.metadata.python_libraries), scenarios=len(graph.scenarios),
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


def neighborhood(graph, focus, depth=2, direction="both", limit=60):
    """Traverse each direction independently, never invent a target for an unresolved call."""
    if focus not in graph.nodes or depth not in (1, 2, 3, 4) or direction not in ("both", "in", "out"):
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
    for caller in ids:
        for edge in graph.edges.get(caller, ()):
            if edge["target"] in ids:
                groups[caller, edge["target"]].append(
                    {field: edge[field] for field in ("name", "line", "role", "arity")})
    lines = ["flowchart LR", "  classDef focus fill:#006b64,color:#fff,stroke:#004b47,stroke-width:3px",
             "  classDef test fill:#e8effb,color:#224777,stroke:#5483c4",
             "  classDef catalog fill:#e3f5ef,color:#09574e,stroke:#35a58e",
             "  classDef local fill:#fff,color:#142d37,stroke:#79929d"]
    nodes = []
    for ident, key in ids.items():
        node = graph.nodes[ident]
        style = "focus" if ident == focus else {"testcase": "test", "library": "catalog"}.get(
            node["kind"], "local")
        lines.append(f'  {key}["{_label(node)}"]:::{style}')
        nodes.append(dict(key=key, id=ident))
    links = []
    for (caller, target), sites in groups.items():
        key = f"e{len(links)}"
        label = f"|{len(sites)}|" if len(sites) > 1 else ""
        lines.append(f"  {ids[caller]} {key}@-->{label} {ids[target]}")
        links.append(dict(key=key, caller=caller, target=target, sites=sites))
    return dict(focus=focus, nodes=nodes, links=links, truncated=truncated,
                mermaid="\n".join(lines) + "\n")
