from pathlib import Path
from typing import Dict, List


DEFAULT_TYPES = {
    "robot": [".robot"],
    "resource": [".resource"],
    "python": [".py"],
}

DEFAULT_EXCLUDES = {".git", ".venv", "venv", ".idea", "__pycache__", "node_modules"}


def scan_workspace(
    base_path: Path,
    file_types: Dict[str, List[str]] | None = None,
    exclude_dirs: List[str] | None = None,
) -> Dict[str, List[Path]]:
    """
    Recursively scan a workspace directory and return categorized file paths.

    Parameters
    ----------
    base_path : Path
        Root directory to search.
    file_types : dict[str, list[str]] | None
        Mapping of category -> list of file extensions
        If None, DEFAULT_TYPES is used.
    exclude_dirs : list[str] | None
        Folder names to ignore during traversal.

    Returns
    -------
    dict[str, list[Path]]
    """
    base_path = Path(base_path).resolve()

    if not base_path.exists():
        raise ValueError(f"Base path does not exist: {base_path}")

    types = file_types or DEFAULT_TYPES
    excl = set(DEFAULT_EXCLUDES)
    if exclude_dirs:
        excl.update(exclude_dirs)

    results: Dict[str, List[Path]] = {key: [] for key in types.keys()}

    for path in base_path.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue

        parts = {p.name for p in path.relative_to(base_path).parents}
        if parts & excl:
            continue

        ext = path.suffix.lower()
        for category, extensions in types.items():
            if ext in extensions:
                results[category].append(path)
                break

    return results
