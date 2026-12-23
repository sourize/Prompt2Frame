import pytest

from src.check import Rejected, check

SCRIPT = """
from manim import *
import numpy as np

class Film(Scene):
    def dot(self, x):
        return Dot([x, 0, 0], color=RED)

    def construct(self):
        self.t = ValueTracker(0)
        dots = VGroup(*[self.dot(i) for i in range(5)])
        line = always_redraw(lambda: Line(ORIGIN, UP * self.t.get_value()))
        curve = ParametricFunction(lambda u: np.array([u, np.sin(u), 0]), t_range=[-PI, PI])
        label = Text(f"n = {len(dots)}")
        cue("five dots")
        self.play(LaggedStart(*[GrowFromCenter(d) for d in dots]), rate_func=rate_functions.ease_out_bounce)
        self.play(self.t.animate.set_value(2), Create(curve), Write(label))
        self.wait(1)
"""


def body(*lines: str) -> str:
    inner = "\n".join("        " + line for line in lines)
    return f"from manim import *\nclass Film(Scene):\n    def construct(self):\n{inner}\n"


def test_a_normal_script_passes():
    check(SCRIPT)


@pytest.mark.parametrize(
    "line",
    [
        "open('/etc/passwd')",
        "eval('1')",
        "exec('1')",
        "__import__('os')",
        "getattr(self, 'renderer')",
        "np.load('/proc/self/environ')",
        "np.fromfile('/proc/self/environ')",
        "np.savetxt('x', [1])",
        "f = np\n        f.lib",
        "().__class__.__bases__",
        "Circle.__init__.__globals__",
        "Text('{0.__init__.__globals__}'.format(Circle()))",
        "str.format('{0}', 1)",
        "self.renderer.file_writer",
        "self.renderer = 1",
        "config.media_dir",
        "ImageMobject('/etc/passwd')",
        "SVGMobject('/etc/passwd')",
        "Code('/etc/passwd')",
        "self.add_sound('x')",
        "Circle().get_image().save('x')",
        "import os",
        "from os import system",
        "global x",
        "__x = 1",
        "x = _y",
        "Circle()._y",
        "Circle(_y=1)",
        "x = 10 ** 9999999",
        "f = lambda self: self.anything",
        "self = Circle()",
        "try:\n            pass\n        except Exception as e:\n            pass",
        "with Circle() as c:\n            pass",
        "assert False",
        "del self",
        "x = (yield)",
        "x = b'1'",
    ],
)
def test_escapes_are_refused(line):
    if line == "self.renderer = 1":
        line += "\n        Circle().renderer"  # defining a name on self must not open it on other objects
    with pytest.raises(Rejected):
        check(body(line))


@pytest.mark.parametrize(
    "code",
    [
        "import math, ctypes\n" + SCRIPT,  # the old allowlist matched substrings, so this passed
        "from manim import *, os\n" + SCRIPT,
        "import numpy as math\n" + SCRIPT,
        "from manim.utils import *\n" + SCRIPT,
        SCRIPT + "\nclass Second(Scene):\n    pass",
        SCRIPT.replace("(Scene)", "(Scene, Circle)"),
        SCRIPT.replace("(Scene)", "(Circle)"),
        SCRIPT.replace("(Scene)", "(Scene, metaclass=type)"),
        SCRIPT.replace("def dot", "@staticmethod\n    def dot"),
        SCRIPT.replace("construct", "build"),
        "x = 1",
        "class Film(Scene:",
        "-" * 7000 + "1",
        "#" * 9000,
    ],
)
def test_bad_shapes_are_refused(code):
    with pytest.raises(Rejected):
        check(code)
