import robot.api.deco as deco
from robot.api.deco import keyword

class KeywordVariants:
    @keyword
    def variant1(self):
        pass

    @deco.keyword
    def variant2(self):
        pass