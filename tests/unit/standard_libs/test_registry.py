from rf_rag.standard_libs.registry import STANDARD_LIBRARIES

def test_standard_libs_registry_contains_builtin():
    assert "BuiltIn" in STANDARD_LIBRARIES
