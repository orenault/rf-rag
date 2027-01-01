"""Run the RF suites in an isolated process and retain the Robot reports."""
import os
from pathlib import Path
import tempfile

from robot import run
from check_languages import check


def main() -> int:
    check()
    suites = Path(__file__).resolve().parent
    output = suites.parents[1] / "build" / "acceptance"
    model = os.environ.get("RF_RAG_TEST_MODEL")
    model_path = Path(model).expanduser().resolve() if model else None
    for name in list(os.environ):
        if name.upper().startswith("RF_RAG_"):
            del os.environ[name]
    os.environ["RF_RAG_SEARCH_ENABLED"] = "true" if model_path else "false"
    if model_path:
        os.environ["RF_RAG_EMBEDDINGS_MODEL"] = str(model_path)
    else:
        print("No RF_RAG_TEST_MODEL: running the model-free acceptance tests.")
    previous = Path.cwd()
    with tempfile.TemporaryDirectory() as workdir:
        os.chdir(workdir)
        try:
            return run(str(suites), outputdir=str(output), exclude=[] if model_path else ["model"])
        finally:
            os.chdir(previous)


if __name__ == "__main__":
    raise SystemExit(main())
