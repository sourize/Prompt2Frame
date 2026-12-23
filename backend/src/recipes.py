"""Short worked patterns for subjects models draw badly. One is added to the request when the sentence matches.

Each is the body of construct(), and tests/test_kit.py draws all of them.
"""

import re

RECIPES = [
    (r"neural net|perceptron|deep learning", """
layers = VGroup(*[VGroup(*[Circle(radius=0.27, stroke_width=0, fill_color=GRAY, fill_opacity=1) for _ in range(n)]).arrange(DOWN, buff=0.3) for n in (4, 6, 6, 3)])
layers.arrange(RIGHT, buff=2.2)
wires = [VGroup(*[Line(p.get_center(), q.get_center(), color=GRAY, stroke_width=1.5) for p in a for q in b]).set_z_index(-1) for a, b in zip(layers[:-1], layers[1:])]
self.play(LaggedStart(*[FadeIn(x) for x in layers], lag_ratio=0.15), *[Create(w) for w in wires])
for i, hue in enumerate((BLUE, TEAL, PURPLE, ORANGE)):
    if i:
        self.play(wires[i - 1].animate.set_stroke(hue, width=2.5), run_time=0.7)
    self.play(LaggedStart(*[x.animate.set_fill(hue).scale(1.2) for x in layers[i]], lag_ratio=0.1), run_time=0.7)
self.wait(1.5)"""),
    (r"\bbst\b|(search|binary) tree|family tree|decision tree", """
pairs = [(8, 3), (8, 10), (3, 1), (3, 6)]
g = tree(pairs, BLUE)
self.play(GrowFromCenter(g.vertices[8]))
for parent, child in pairs:
    self.play(Create(g.edges[(parent, child)]), GrowFromCenter(g.vertices[child]), run_time=0.7)
for value in (8, 3):
    self.play(tint(g.vertices[value], YELLOW), run_time=0.6)
self.play(tint(g.vertices[6], GREEN))
self.play(Indicate(g.vertices[6], color=GREEN))
self.wait(1.5)"""),
    (r"square wave|fourier|harmonic|(waves?|sines?) (that )?add|sum of .*(wave|sine)", """
axes = chart([0, 4 * PI], [-1.5, 1.5], "time", "height")
def total(n):
    return lambda x: sum(4 / PI * np.sin((2 * k + 1) * x) / (2 * k + 1) for k in range(n))
self.play(FadeIn(axes))
curve = axes.plot(total(1), color=BLUE, stroke_width=6)
self.play(Create(curve), run_time=1.2)
for n, hue in ((2, TEAL), (3, ORANGE), (4, RED)):
    part = axes.plot(lambda x, k=n - 1: 4 / PI * np.sin((2 * k + 1) * x) / (2 * k + 1), color=hue, stroke_width=4)
    self.play(Create(part), run_time=0.8)
    self.play(Transform(curve, axes.plot(total(n), color=BLUE, stroke_width=6)), FadeOut(part))
self.wait(1.5)"""),
    (r"pythagor|right.angled? triangle|right triangle", """
A, B, C = np.array([0, 0, 0]), np.array([2, 0, 0]), np.array([0, 1.5, 0])
shape = Polygon(A, B, C, color=INK, stroke_width=5, fill_color=GRAY, fill_opacity=0.4)
sq_a, sq_b, sq_c = square_on(A, C, shape, "a²", BLUE), square_on(A, B, shape, "b²", ORANGE), square_on(B, C, shape, "c²", GREEN)
VGroup(shape, sq_a, sq_b, sq_c).scale(1.05).move_to(LEFT * 2.6)
self.play(Create(shape))
self.play(GrowFromCenter(sq_a), GrowFromCenter(sq_b))
self.play(GrowFromCenter(sq_c))
sums = Text("a² + b² = c²", font_size=48).move_to(RIGHT * 3.6)
self.play(Write(sums), Indicate(sq_a, color=BLUE), Indicate(sq_b, color=ORANGE))
self.play(Indicate(sq_c, color=GREEN))
self.wait(1.5)"""),
    (r"gradient descent|(lowest|minimum) point|learning rate|\bslope\b|derivative", """
axes = chart([-3, 3], [0, 5], "x", "f(x)")
f, slope = (lambda x: 0.5 * x * x + 0.3), (lambda x: x)
self.play(FadeIn(axes), Create(axes.plot(f, color=BLUE, stroke_width=6)))
def line_at(x):
    d = 0.8 / np.sqrt(1 + slope(x) ** 2)
    return Line(axes.c2p(x - d, f(x) - d * slope(x)), axes.c2p(x + d, f(x) + d * slope(x)), color=ORANGE, stroke_width=5)
x = -2.8
ball = Dot(axes.c2p(x, f(x)), radius=0.17, color=RED).set_z_index(3)
tangent = line_at(x)
self.play(GrowFromCenter(ball), Create(tangent))
for _ in range(6):
    old, x = x, x - 0.45 * slope(x)
    path = axes.plot(f, x_range=[old, x, 0.02])
    self.play(MoveAlongPath(ball, path), Transform(tangent, line_at(x)), run_time=0.7)
self.play(Indicate(ball, color=GREEN))
self.wait(1.5)"""),
    (r"\brocket|spacecraft|spaceship|satellite", """
back = scenery("day")
self.add(back)
upper = icon("rocket", RED, 1.5)
stage = Rectangle(width=0.5, height=0.9, stroke_width=0, fill_color=GRAY, fill_opacity=1).next_to(upper, DOWN, buff=0)
ship = VGroup(upper, stage).move_to([0, -1.1, 0])
flame = Triangle(color=ORANGE, fill_opacity=1, stroke_width=0).scale(0.28).rotate(PI).next_to(stage, DOWN, buff=0)
self.play(GrowFromEdge(flame, UP), run_time=0.4)
self.play(VGroup(ship, flame).animate.shift(UP * 2.2), Transform(back, scenery("space")), run_time=2, rate_func=rush_into)
self.play(FadeOut(flame), stage.animate.shift(DOWN * 2.5 + LEFT).rotate(1.2).set_opacity(0), upper.animate.shift(UP * 0.5), run_time=1.2)
self.remove(stage)
earth = icon("globe", BLUE, 2.6)
ring = Circle(radius=2.6, color=GRAY, stroke_width=2)
self.play(GrowFromCenter(earth), Create(ring), upper.animate.scale(0.6).move_to([0, 2.6, 0]).rotate(-PI / 2))
self.play(Rotate(upper, angle=-TAU, about_point=ORIGIN), run_time=4, rate_func=linear)
self.wait(1.5)"""),
    (r"water cycle|evaporat|\brain(s|ing|fall)?\b", """
back = scenery("sea")
hill = Polygon([2.2, -1.7, 0], [4.6, 1.2, 0], [7, -1.7, 0], stroke_width=0, fill_color=GREEN, fill_opacity=1)
sun = VGroup(glow(Circle(radius=0.1).move_to([-5, 2.7, 0]), YELLOW), icon("sun", YELLOW, 1.6).move_to([-5, 2.7, 0]))
self.add(back, hill)
self.play(FadeIn(sun, shift=UP * 0.5))
steam = VGroup(*[Arrow([x, -1.5, 0], [x, 0.3, 0], color=INK, stroke_width=5, buff=0) for x in (-3.6, -2.8, -2)])
self.play(LaggedStart(*[GrowArrow(a) for a in steam], lag_ratio=0.2))
cloud = icon("cloud", GRAY, 2.2).move_to([-2.8, 1.8, 0])
self.play(FadeIn(cloud, scale=0.6), steam.animate.shift(UP * 0.8).set_opacity(0))
self.remove(steam)
self.play(cloud.animate.move_to([4.4, 2.5, 0]), run_time=1.5)
drops = VGroup(*[Line([x, 1.6, 0], [x - 0.1, 1.3, 0], color=BLUE, stroke_width=6) for x in (3.5, 4, 4.5, 5, 5.4)])
for _ in range(2):
    fall = drops.copy()
    self.play(LaggedStart(*[d.animate.shift(DOWN * 1.2).set_opacity(0) for d in fall], lag_ratio=0.15), run_time=1)
    self.remove(fall)
self.wait(1.5)"""),
    (r"windows? light|\b(town|city|skyline|buildings?|houses?)\b", """
back = scenery("sunset")
self.add(back)
town, windows = VGroup(), []
for x, w, h in ((-5, 1.6, 2.6), (-2.9, 1.8, 3.6), (-0.6, 1.6, 2.2), (1.6, 1.8, 4), (3.7, 1.5, 2.8), (5.5, 1.5, 2)):
    body = Rectangle(width=w, height=h, stroke_width=0, fill_color="#3b4260", fill_opacity=1).move_to([x, -1.7 + h / 2, 0])
    town.add(body)
    for r in range(int(h / 0.75)):
        for side in (-1, 1):
            pane = Rectangle(width=0.32, height=0.4, stroke_width=0, fill_color="#565f85", fill_opacity=1)
            windows.append(pane.move_to(body.get_top() + DOWN * (0.45 + 0.7 * r) + RIGHT * side * w / 4))
panes = VGroup(*windows)
self.play(FadeIn(town, shift=UP * 0.4), FadeIn(panes, shift=UP * 0.4))
self.play(Transform(back, scenery("night")), run_time=2)
random.shuffle(windows)
self.play(LaggedStart(*[p.animate.set_fill(YELLOW) for p in windows], lag_ratio=0.25), run_time=4)
self.wait(1.5)"""),
]


def recipe(prompt: str) -> str:
    """The first pattern that fits the sentence, or nothing."""
    return next((body.strip() for words, body in RECIPES if re.search(words, prompt, re.I)), "")
