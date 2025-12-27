from robot.api.deco import library, keyword

@library
class WithLibraryDecorator:
    def kw1(self):
        pass

class WithKeywordDecorator:
    @keyword
    def kw2(self):
        pass

class NotALibrary:
    def method(self):
        pass