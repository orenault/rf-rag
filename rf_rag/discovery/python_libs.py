from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Dict
import ast


def _iter_python_files(source: Path | Iterable[Path]) -> Iterable[Path]:
    """
    Normalise la source :
    - si c'est un dossier → scan récursif
    - si c'est un fichier → renvoyer [fichier]
    - si c'est un iterable de fichiers → renvoyer tel quel
    """
    if isinstance(source, Path):
        if source.is_dir():
            return source.rglob("*.py")
        else:
            return [source]

    # Iterable de Paths
    return source


def discover_python_libraries(
    source: Path | Iterable[Path],
) -> List[Dict[str, str]]:
    """
    Découvre les bibliothèques Python Robot Framework.

    Une bibliothèque Python RF est définie comme :
    - une classe
    - décorée par @library (de robot.api.deco)
    - ou contenant Library = True
    """
    python_files = _iter_python_files(source)

    results = []

    for path in python_files:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except Exception:
            continue  # fichier invalide → ignoré

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                is_library = False

                # Vérifier @library
                for decorator in node.decorator_list:
                    if isinstance(decorator, ast.Name) and decorator.id.lower() == "library":
                        is_library = True
                    elif isinstance(decorator, ast.Attribute) and decorator.attr.lower() == "library":
                        is_library = True

                # Vérifier Library = True dans la classe
                for body_item in node.body:
                    if isinstance(body_item, ast.Assign):
                        for target in body_item.targets:
                            if (
                                isinstance(target, ast.Name)
                                and target.id.lower() == "library"
                                and isinstance(body_item.value, ast.Constant)
                                and body_item.value.value is True
                            ):
                                is_library = True

                if is_library:
                    results.append(
                        {
                            "class_name": node.name,
                            "library_name": node.name,
                            "path": path,
                        }
                    )

    return results
