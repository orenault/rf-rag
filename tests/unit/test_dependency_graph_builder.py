from rf_rag.index.dependency_graph_builder import build_dependency_graph

class KW:
    def __init__(self, name, calls):
        self.name = name
        self.calls = calls

class Meta:
    def __init__(self, keywords):
        self.keywords = keywords

def test_builder():
    meta = Meta([KW('A', ['B'])])
    g = build_dependency_graph(meta)
    assert g.get_dependencies('A') == ['B']


def test_workspace_graph_uses_real_robot_and_resource_bodies(tmp_path):
    from rf_rag.index.metadata_builder import build_workspace_metadata

    (tmp_path / "suite.robot").write_text(
        "*** Settings ***\nResource    account.resource\n"
        "*** Test Cases ***\nSmoke\n    Login\n"
        "*** Keywords ***\nLogin\n"
        "    [Documentation]    First line\n"
        "    ...    Second line\n"
        "    [Arguments]    ${user}\n"
        "    # This comment is not a call\n"
        "    ${session}=    Open Session    ${user}\n"
        "    ...    extra argument\n"
        "    Validate Session    ${session}\n"
        "    Validate Session    ${session}\n",
        encoding="utf-8",
    )
    (tmp_path / "account.resource").write_text(
        "*** Keywords ***\nOpen Session\n"
        "    [Documentation]    Start a session\n"
        "    ${token}    ${id}=    Fetch Credentials    ${user}\n"
        "    BuiltIn.Log    Ready\n"
        "    [Teardown]    Close Session\n",
        encoding="utf-8",
    )

    meta = build_workspace_metadata(tmp_path)
    keywords = {kw.name: kw for kw in meta.keywords}
    assert keywords["Login"].documentation == "First line\nSecond line"
    assert keywords["Login"].calls == ["Open Session", "Validate Session", "Validate Session"]
    assert keywords["Open Session"].calls == ["Fetch Credentials", "BuiltIn.Log", "Close Session"]
    graph = meta.dependency_graph
    assert graph.get_dependencies("Login") == ["Open Session", "Validate Session"]
    assert graph.get_dependencies("Open Session") == ["BuiltIn.Log", "Close Session", "Fetch Credentials"]
    assert graph.get_dependencies("Smoke") == []


def test_graph_skips_settings_control_rows_and_unknown_sections(tmp_path):
    from rf_rag.index.metadata_builder import build_workspace_metadata

    (tmp_path / "flow.robot").write_text(
        "*** Keywords ***\nCheck\n"
        "    [Tags]    smoke\n"
        "    [Teardown]    NONE\n"
        "    IF    ${enabled}\n"
        "        Do Work    ${value}\n"
        "    ELSE\n"
        "        Log    Disabled\n"
        "    END\n"
        "    ${dynamic}\n"
        "    RETURN    ${value}\n"
        "*** Variables ***\n"
        "${enabled}    True\n"
        "*** Comments ***\n"
        "Not a keyword\n    Not a call\n",
        encoding="utf-8",
    )
    meta = build_workspace_metadata(tmp_path)
    assert [kw.name for kw in meta.keywords] == ["Check"]
    assert meta.dependency_graph.get_dependencies("Check") == ["Do Work", "Log"]


def test_direct_graph_preserves_cycles_without_recursive_expansion(tmp_path):
    from rf_rag.index.metadata_builder import build_workspace_metadata

    (tmp_path / "cycle.resource").write_text(
        "*** Keywords ***\nFirst Step\n    Second Step\n"
        "Second Step\n    First Step\n    Third Step\n"
        "Third Step\n    Third Step\n",
        encoding="utf-8",
    )
    graph = build_workspace_metadata(tmp_path).dependency_graph
    assert graph.get_dependencies("first_step") == ["Second Step"]
    assert graph.get_dependencies("Second Step") == ["First Step", "Third Step"]
    assert graph.get_dependencies("Third Step") == ["Third Step"]


def test_graph_combines_homonyms_and_deduplicates_repeated_edges(tmp_path):
    from rf_rag.index.metadata_builder import build_workspace_metadata

    for filename, body in [("a.robot", "Send"), ("b.resource", "Send"), ("c.robot", "Receive")]:
        (tmp_path / filename).write_text(
            f"*** Keywords ***\nRun Flow\n    {body}\n", encoding="utf-8",
        )
    graph = build_workspace_metadata(tmp_path).dependency_graph
    assert graph.get_dependencies("RUN_FLOW") == ["Receive", "Send"]
