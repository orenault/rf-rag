from pathlib import Path
from rf_rag.discovery.python_libs import discover_python_libraries

DATA = Path(__file__).parent / "data" / "python_libs"


# ---------------------------------------------------------
# VALID LIBRARY DETECTION
# ---------------------------------------------------------

def test_detect_valid_library():
    """Test detection of library with @library decorator."""
    file = DATA / "with_library_decorator.py"

    libs = discover_python_libraries([file])
    assert len(libs) == 1

    lib = libs[0]
    assert lib.class_name == "MyLib"
    assert lib.documentation == "This is MyLib."

    names = [kw.name for kw in lib.keywords]
    assert names == ["kw1", "Helper"]


def test_detect_library_with_keyword_decorator_only():
    """Test detection of library without @library decorator but with @keyword on methods."""
    file = DATA / "with_keyword_decorator_only.py"

    libs = discover_python_libraries([file])
    assert len(libs) == 1

    lib = libs[0]
    assert lib.class_name == "KeywordOnly"
    assert lib.documentation == "Library without @library decorator."

    names = [kw.name for kw in lib.keywords]
    assert "my_keyword" in names
    assert "another_keyword" in names
    assert "not_a_keyword" in names  # all public methods are keywords


def test_class_without_library_or_keyword_decorator_ignored():
    """Test that a class without @library and without @keyword is NOT detected."""
    file = DATA / "without_any_decorator.py"

    libs = discover_python_libraries([file])
    assert len(libs) == 0


def test_library_with_both_decorators():
    """Test that @library + @keyword both work together."""
    file = DATA / "with_both_decorators.py"

    libs = discover_python_libraries([file])
    assert len(libs) == 1

    lib = libs[0]
    assert lib.class_name == "BothDecorators"

    names = [kw.name for kw in lib.keywords]
    assert "explicit_keyword" in names
    assert "implicit_keyword" in names


def test_detect_first_class_only():
    """Test that only classes matching criteria are detected."""
    file = DATA / "first_class_only.py"

    libs = discover_python_libraries([file])
    assert len(libs) == 1
    assert libs[0].class_name == "A"


def test_multiple_libraries_with_different_detection_methods():
    """Test file with multiple classes detected via different methods."""
    file = DATA / "multiple_classes_mixed.py"

    libs = discover_python_libraries([file])
    assert len(libs) == 2

    names = {lib.class_name for lib in libs}
    assert names == {"WithLibraryDecorator", "WithKeywordDecorator"}


# ---------------------------------------------------------
# PRIVATE + MAGIC METHODS IGNORED
# ---------------------------------------------------------

def test_private_and_magic_methods_are_ignored():
    """Test that private and magic methods are not exposed as keywords."""
    file = DATA / "ignore_private_magic.py"

    libs = discover_python_libraries([file])
    kws = [kw.name for kw in libs[0].keywords]

    assert kws == ["public"]


# ---------------------------------------------------------
# DECORATOR FORMS
# ---------------------------------------------------------

def test_decorator_variants():
    """Test different import forms of @library decorator."""
    file = DATA / "decorator_variants_library.py"

    libs = discover_python_libraries([file])
    assert len(libs) == 1
    assert libs[0].class_name == "LibX"
    assert [k.name for k in libs[0].keywords] == ["Hello"]


def test_keyword_decorator_variants():
    """Test different forms of @keyword decorator."""
    file = DATA / "decorator_variants_keyword.py"

    libs = discover_python_libraries([file])
    assert len(libs) == 1
    assert libs[0].class_name == "KeywordVariants"


# ---------------------------------------------------------
# FUNCTIONAL ROOT SCAN
# ---------------------------------------------------------

def test_scan_folder():
    """Test scanning a folder for libraries."""
    folder = DATA / "scan_folder"

    libs = discover_python_libraries(folder)
    assert len(libs) == 1
    assert libs[0].class_name == "L1"
