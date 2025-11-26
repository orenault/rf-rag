from pathlib import Path
from rf_rag.fs.file_walker import scan_workspace


def test_scan_workspace_detects_resource_files(tmp_path):
    # Create a fake resource file
    resource_file = tmp_path / "Common.resource"
    resource_file.write_text("*** Keywords ***\nDummy")

    result = scan_workspace(tmp_path)

    assert "resource" in result
    assert len(result["resource"]) == 1
    assert result["resource"][0].name == "Common.resource"
