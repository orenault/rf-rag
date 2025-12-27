from robot.api.deco import keyword

class KeywordOnly:
    """Library without @library decorator."""

    @keyword
    def my_keyword(self):
        """My keyword doc"""
        pass

    @keyword
    def another_keyword(self):
        pass

    def not_a_keyword(self):
        """This should not be detected as keyword."""
        pass