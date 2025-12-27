from robot.api.deco import keyword, library


@library
class ExampleLibrary:
    """Example library used for endpoint testing."""

    @keyword
    def first_keyword(self):
        """Documentation for first keyword."""
        pass

    @keyword
    def second_keyword(self):
        """Documentation for second keyword."""
        pass

    def _private_helper(self):
        """This method must not be exposed as a keyword."""
        pass