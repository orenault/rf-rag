from rf_rag.standard_libs.spec import StandardLibrarySpec


STANDARD_LIBRARIES: list[StandardLibrarySpec] = [
    # --- Robot Framework core libraries ---
    StandardLibrarySpec(
        name="BuiltIn",
        category="core",
        import_name="BuiltIn",
        documentation_source="robot",
    ),
    StandardLibrarySpec(
        name="Collections",
        category="core",
        import_name="Collections",
        documentation_source="robot",
    ),
    StandardLibrarySpec(
        name="String",
        category="core",
        import_name="String",
        documentation_source="robot",
    ),
    StandardLibrarySpec(
        name="OperatingSystem",
        category="core",
        import_name="OperatingSystem",
        documentation_source="robot",
    ),
    StandardLibrarySpec(
        name="DateTime",
        category="core",
        import_name="DateTime",
        documentation_source="robot",
    ),
    StandardLibrarySpec(
        name="Process",
        category="core",
        import_name="Process",
        documentation_source="robot",
    ),
    StandardLibrarySpec(
        name="XML",
        category="core",
        import_name="XML",
        documentation_source="robot",
    ),

    # --- De-facto standard external libraries ---
    StandardLibrarySpec(
        name="JSONLibrary",
        category="external",
        import_name="JSONLibrary",
        documentation_source="python",
    ),
    StandardLibrarySpec(
        name="RequestsLibrary",
        category="external",
        import_name="RequestsLibrary",
        documentation_source="python",
    ),
    StandardLibrarySpec(
        name="Browser",
        category="external",
        import_name="Browser",
        documentation_source="python",
    ),
    StandardLibrarySpec(
        name="SeleniumLibrary",
        category="external",
        import_name="SeleniumLibrary",
        documentation_source="python",
    ),
]
