from robot.api.deco import library

@library
class A:
    def kw(self):
        pass

class B:
    def not_kw(self):
        pass