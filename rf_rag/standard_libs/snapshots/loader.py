import json
from pathlib import Path

def load_library_snapshot(name: str):
    path = Path(__file__).parent / f"{name.lower()}.json"
    return json.loads(path.read_text(encoding="utf-8"))
