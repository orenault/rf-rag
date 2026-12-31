"""Local Gherkin inventory. Never execute steps or infer a binding from a similar name."""
import re
from pathlib import Path

from rf_rag.fs.file_walker import scan_workspace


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
