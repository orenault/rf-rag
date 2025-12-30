from typing import Any

from robot.libdocpkg import LibraryDocumentation

from rf_rag.standard_libs.fetchers.base import LibraryDocsFetcher


class RobotCoreLibraryDocsFetcher(LibraryDocsFetcher):
    """
    Fetch documentation for Robot Framework core libraries
    using Robot Framework libdoc.
    """

    def fetch(self, import_name: str) -> list[dict[str, Any]]:
        libdoc = LibraryDocumentation(import_name)

        docs: list[dict[str, Any]] = []

        for keyword in libdoc.keywords:
            docs.append(
                {
                    "name": keyword.name,
                    "documentation": keyword.doc or "",
                    "arguments": keyword.args,
                    "source": import_name,
                }
            )

        return docs
