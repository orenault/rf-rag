from robot.api.deco import library, keyword

@library
class BothDecorators:
    """Library with both decorators."""

    @keyword
    def explicit_keyword(self):
        """Explicitly marked."""
        pass

    def implicit_keyword(self):
        """Public method."""
        pass