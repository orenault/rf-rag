from robot.api.deco import keyword, library


@library
class ExampleLibrary:
    """Example Python RF library"""

    @keyword
    def first_keyword(self):
        """Documentation for first keyword."""
        pass
