"""Separate RF BDD test cases from Gherkin scenarios. Neither requires execution."""
import re
from pathlib import Path

from rf_rag.fs.file_walker import scan_workspace


def bdd_tests(graph):
    """Project existing call sites, including a resolved template body once per test."""
    def steps(caller):
        return [{key: edge[key] for key in ("name", "line", "status", "target", "caller",
                                            "prefix", "phase", "language")}
                for edge in graph.edges.get(caller, ()) if edge.get("bdd")]

    result = {}
    for ident, suite in graph.parents.items():
        test = graph.nodes[ident]
        body = steps(ident)
        template = None
        rows = [edge for edge in graph.edges.get(ident, ()) if edge["role"] == "template"]
        if rows and rows[0]["target"]:
            target = rows[0]["target"]
            body = steps(target)
            template = dict(id=target, name=graph.nodes[target]["name"], lines=[row["line"] for row in rows])
        if body:
            result[ident] = dict(id=ident, suite=suite, name=test["name"], source=test["source"],
                                 line=test["line"], project=test.get("project"),
                                 project_label=test.get("project_label"), steps=body, template=template)
    return result


def scenarios(root: Path):
    # Match the canonical root used by scan_workspace, including temporary path aliases.
    root = Path(root).resolve()
    result = []
    for path in sorted(scan_workspace(root, {"feature": [".feature"]})["feature"]):
        feature = ""
        current = None
        for line, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            row = raw.strip()
            if re.match(r"^(Feature|Fonctionnalité|Funktionalität)\s*:", row):
                feature = row.split(":", 1)[1].strip()
                current = None
            elif re.match(r"^(Scenario(?: Outline)?|Scénario|Plan du scénario|Szenario)\s*:", row):
                current = dict(name=row.split(":", 1)[1].strip(), feature=feature,
                               source=path.relative_to(root).as_posix(), line=line, steps=[])
                result.append(current)
            elif current and re.match(r"^(Given|When|Then|And|But|Étant donné|Quand|Alors|Et|Mais|"
                                      r"Angenommen|Wenn|Dann|Und|Aber|\*)\s+", row):
                current["steps"].append(row)
    return result
