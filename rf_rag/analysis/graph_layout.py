"""Column assignments for the visible subgraph, independent of Mermaid's ranks."""
from collections import defaultdict, deque

CONTEXT = {"project": "projectLabel", "suite": "suite", "testcase": "testcase"}


def _distances(roots, neighbors):
    distances = dict.fromkeys(roots, 0)
    queue = deque(roots)
    while queue:
        caller = queue.popleft()
        for target in neighbors[caller]:
            if target not in distances:
                distances[target] = distances[caller] + 1
                queue.append(target)
    return distances


def _by_calls(roots, keywords, forward, reverse, direction):
    # A cycle can put the same keyword on both sides. Prefer the outgoing path
    # only if the selected direction includes it.
    outgoing = _distances(roots, forward) if direction != "in" else {k: 0 for k in roots}
    incoming = _distances(roots, reverse) if direction != "out" else {}
    groups = defaultdict(list)
    for ident in keywords:
        rank = outgoing[ident] if ident in outgoing else -incoming[ident]
        groups[rank].append(ident)
    return [dict(label="focus" if rank == 0 else "callers" if rank < 0 else "callLevel",
                 distance=abs(rank), ids=groups[rank]) for rank in sorted(groups)]


def _by_role(graph, keywords):
    """Infer presentation roles from RF evidence, not from filenames or English words."""
    bdd = {ident for ident in keywords if any(e.get("bdd") for e in graph.reverse.get(ident, ()))}
    # A template wrapping BDD steps belongs with those steps, not with its data rows.
    bdd.update(ident for ident in keywords
               if any(e["role"] == "template" for e in graph.reverse.get(ident, ()))
               and any(e.get("bdd") for e in graph.edges.get(ident, ())))
    groups = defaultdict(list)
    for ident in keywords:
        kind = graph.definition(ident)["kind"]
        if kind == "library":
            role = "core"
        elif kind == "python":
            role = "technical"
        elif ident in bdd:
            role = "features"
        elif any(e["caller"] in bdd or e["caller"] in graph.parents
                 for e in graph.reverse.get(ident, ())):
            role = "functional"
        else:
            role = "technical"
        groups[role].append(ident)
    return [dict(label=role, ids=groups[role]) for role in ("features", "functional", "technical", "core")]


def graph_layouts(graph, diagram, direction="both"):
    """Exactly one position per visible definition. Containment never counts as a call."""
    context = {kind: [] for kind in CONTEXT}
    keywords = []
    for node in diagram["nodes"]:
        if node["kind"] in context:
            context[node["kind"]].append(node["id"])
        else:
            keywords.append(node["id"])
    columns = [dict(label=CONTEXT[kind], ids=ids) for kind, ids in context.items() if ids]
    forward, reverse = defaultdict(list), defaultdict(list)
    for link in diagram["links"]:
        if link.get("kind") != "contains":
            forward[link["caller"]].append(link["target"])
            reverse[link["target"]].append(link["caller"])
    focus = diagram["focus"]
    # For a suite or project, all visible tests are roots at distance zero.
    roots = context["testcase"] if focus in context["project"] or focus in context["suite"] else [focus]
    calls = _by_calls(roots, keywords, forward, reverse, direction)
    return dict(calls=columns + calls, layers=columns + _by_role(graph, keywords))
