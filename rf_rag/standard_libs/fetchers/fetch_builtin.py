from rf_rag.standard_libs.fetchers.robot_core import (
    RobotCoreLibraryDocsFetcher,
)


def fetch_builtin_docs() -> list[dict]:
    fetcher = RobotCoreLibraryDocsFetcher()
    return fetcher.fetch("BuiltIn")
