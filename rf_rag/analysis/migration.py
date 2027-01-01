"""Conservative static checks. Never include call argument values in a report."""
import csv
from io import StringIO
import re

from rf_rag.core.keyword_names import keyword_key


def _bind(signature, values):
    positional, required, names = [], set(), set()
    named_only = varargs = kwargs = False
    for raw in signature:
        spec = raw.strip()
        if spec == "*":
            named_only = True
            continue
        if spec == "/":
            return "manual"
        if spec.startswith("**") or spec.startswith("&{"):
            kwargs = True
            continue
        if spec.startswith("*") or spec.startswith("@{"):
            varargs = named_only = True
            continue
        match = re.fullmatch(r"(?:\$\{([^{}]+)\}|([\w-]+))(?:\s*:[^=]+)?(?:\s*=(.*))?", spec)
        if not match:
            return "manual"
        name = match[1] or match[2]
        names.add(name)
        if not named_only:
            positional.append(name)
        if match[3] is None:
            required.add(name)
    supplied = set()
    named = False
    count = 0
    for value in values:
        if re.search(r"[@&]\{", value):
            return "manual"
        name, sep, _ = value.partition("=")
        if sep and ("$" in name or "\\" in name):
            return "manual"
        if sep and (name in names or kwargs):
            if name in supplied:
                return "duplicate_argument"
            named = True
            supplied.add(name)
        elif sep:
            # Unknown name=value may be a positional literal in Robot Framework.
            return "manual"
        elif named:
            return "manual"
        elif count < len(positional):
            supplied.add(positional[count])
            count += 1
        elif not varargs:
            return "too_many_arguments"
    if required - supplied:
        return "missing_argument"
    return "compatible"


def check_call(before, after, call):
    if not after:
        return "breaking", "removed"
    name = keyword_key(call.name.rsplit(".", 1)[-1])
    languages = [t.language for t in before.translations if keyword_key(t.name) == name]
    if keyword_key(before.name) == name:
        languages.append("")
    if not languages:
        return "review", "manual"
    if any(keyword_key(after.label(locale)) != name for locale in languages):
        return "review", "renamed"
    if before.args != after.args:
        if _bind(before.args, call.args) != "compatible":
            return "review", "manual"
        reason = _bind(after.args, call.args)
        if reason == "manual":
            return "review", reason
        if reason != "compatible":
            return "breaking", reason
    if after.deprecated:
        return "review", "deprecated"
    return "compatible", "compatible"


def findings(graph, library, changes):
    by_key = {item["key"]: item for item in changes}
    result = []
    affected = {}
    for caller, (_, steps) in graph.steps.items():
        node = graph.nodes[caller]
        for call, edge in zip(steps, graph.edges.get(caller, ())):
            if not edge["target"]:
                continue
            target = graph.nodes[edge["target"]]
            item = by_key.get(target["key"])
            if (not item or target["kind"] != "library" or target["parent"] != library.name
                    or target["version"] != library.version
                    or target["id"] != graph.keyword_id(library, target["key"])):
                continue
            status, reason = check_call(item["before"], item["after"], call)
            if caller not in affected:
                affected[caller] = [node] if node["kind"] == "testcase" else [
                    row["test"] for row in graph.context(caller)["tests"]]
            tests = affected[caller]
            result.append(dict(caller=caller, source=node["source"], line=call.line,
                               project=node.get("project"), project_label=node.get("project_label"),
                               name=call.name, keyword=target["name"], status=status, reason=reason,
                               tests=[t["id"] for t in tests], test_names=[t["name"] for t in tests]))
    return sorted(result, key=lambda row: (row["source"], row["line"]))


def as_csv(report):
    """Quote cells and guard user-controlled strings against spreadsheet formulas."""
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(["library", "old", "new", "source", "line", "call", "keyword",
                     "status", "reason", "tests"])
    for row in report["findings"]:
        cells = [report["library"], report["old"], report["new"], row["source"], row["line"],
                 row["name"], row["keyword"], row["status"], row["reason"], " | ".join(row["test_names"])]
        writer.writerow(["'" + cell if isinstance(cell, str) and cell.lstrip().startswith(
            ("=", "+", "-", "@", "\t", "\r", "\n")) else cell for cell in cells])
    return output.getvalue()
