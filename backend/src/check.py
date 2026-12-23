"""Static check for model-written scripts.

Scripts are treated as a small language that happens to look like Python: every
syntax node, name and attribute must be on a list here, and everything else is
refused. This is the first of two walls. The second is the locked-down process
in stage.py, which assumes this one has already been beaten.
"""

import ast

MAX_CHARS = 8000
MAX_NODES = 4000
MAX_NUMBER = 100_000

MODULES = {"np": "numpy", "math": "math", "random": "random"}
SCENES = {"Scene", "MovingCameraScene", "ThreeDScene"}

BUILTINS = set(
    "abs all any bool dict divmod enumerate filter float int isinstance len list map max min "
    "pow range reversed round set slice sorted str sum super tuple zip".split()
)

# Everything a script can use from Manim. Nothing here reads or writes a file it
# is told to: ImageMobject, SVGMobject, Code, config and friends are left out.
MANIM = set(
    """
    Scene MovingCameraScene ThreeDScene
    Mobject VMobject VGroup Group VDict ValueTracker ComplexValueTracker TracedPath always_redraw
    Circle Dot AnnotationDot Ellipse Arc ArcBetweenPoints CurvedArrow CurvedDoubleArrow Annulus AnnularSector Sector
    Line DashedLine Arrow DoubleArrow Vector Elbow TangentLine Angle RightAngle CubicBezier ArcPolygon
    Polygon RegularPolygon Polygram RegularPolygram Star Triangle Square Rectangle RoundedRectangle Cutout ConvexHull
    DashedVMobject SurroundingRectangle BackgroundRectangle Underline Cross Brace BraceBetweenPoints
    Union Difference Intersection Exclusion
    Text Paragraph Integer DecimalNumber Table
    Axes ThreeDAxes NumberPlane NumberLine ComplexPlane PolarPlane
    ParametricFunction FunctionGraph ImplicitFunction Graph DiGraph ArrowVectorField StreamLines
    Surface Sphere Cube Prism Cone Cylinder Torus Line3D Arrow3D Dot3D
    Tetrahedron Octahedron Icosahedron Dodecahedron
    Create Uncreate Write Unwrite DrawBorderThenFill ShowIncreasingSubsets ShowSubmobjectsOneByOne SpiralIn
    AddTextLetterByLetter RemoveTextLetterByLetter
    FadeIn FadeOut GrowFromCenter GrowFromPoint GrowFromEdge GrowArrow SpinInFromNothing
    Transform ReplacementTransform TransformFromCopy ClockwiseTransform CounterclockwiseTransform MoveToTarget
    FadeTransform FadeTransformPieces FadeToColor ScaleInPlace ShrinkToCenter Restore CyclicReplace Swap
    TransformMatchingShapes ApplyFunction ApplyPointwiseFunction ApplyMatrix ApplyComplexFunction ApplyMethod
    Rotate Rotating MoveAlongPath Homotopy PhaseFlow
    Indicate Flash FocusOn Circumscribe ShowPassingFlash Wiggle ApplyWave Blink Broadcast
    AnimationGroup Succession LaggedStart LaggedStartMap ChangeSpeed Wait Add
    UpdateFromFunc UpdateFromAlphaFunc MaintainPositionRelativeTo
    UP DOWN LEFT RIGHT IN OUT ORIGIN UL UR DL DR PI TAU DEGREES
    SMALL_BUFF MED_SMALL_BUFF MED_LARGE_BUFF LARGE_BUFF DEFAULT_STROKE_WIDTH DEFAULT_FONT_SIZE
    BOLD NORMAL ITALIC MEDIUM LIGHT SEMIBOLD
    interpolate_color color_gradient ManimColor interpolate inverse_interpolate
    normalize midpoint rotate_vector angle_of_vector angle_between_vectors line_intersection
    """.split()
)

# Usable bare or as rate_functions.<name>.
RATES = set("linear smooth smoothstep smootherstep rush_into rush_from slow_into double_smooth there_and_back "
            "there_and_back_with_pause running_start wiggle lingering exponential_decay".split()) | {
    f"ease_{way}_{curve}" for way in ("in", "out", "in_out")
    for curve in ("sine", "quad", "cubic", "quart", "quint", "expo", "circ", "back", "elastic", "bounce")
}  # fmt: skip

# Colour names are redrawn in the house inks, so they come from stage.py, not Manim.
HUES = "RED ORANGE YELLOW GOLD GREEN TEAL BLUE PURPLE MAROON PINK".split()
COLORS = (
    {f"{h}{s}" for h in HUES for s in ("", "_A", "_B", "_C", "_D", "_E")}
    | {f"GR{v}Y{s}" for v in "AE" for s in ("", "_A", "_B", "_C", "_D", "_E")}
    | set("INK PAPER WHITE BLACK BROWN LIGHT_BROWN DARK_BROWN LIGHT_PINK DARK_BLUE LIGHT_GRAY DARK_GRAY "
          "LIGHT_GREY DARK_GREY LIGHTER_GRAY DARKER_GRAY PURE_RED PURE_GREEN PURE_BLUE".split())
)

# Our own parts, from kit.py.
KIT = set("title say icon card cells bars swap row column place connect send network tree chart square_on scenery stand tint glow".split())

NAMES = BUILTINS | MANIM | COLORS | RATES | KIT | set(MODULES) | {"cue", "rate_functions"}

ATTRS = set(
    """
    play wait add remove clear bring_to_front bring_to_back add_foreground_mobject add_foreground_mobjects
    remove_foreground_mobject mobjects time camera frame
    set_camera_orientation move_camera begin_ambient_camera_rotation stop_ambient_camera_rotation
    add_fixed_in_frame_mobjects add_fixed_orientation_mobjects begin_3dillusion_camera_rotation
    animate target generate_target save_state restore saved_state copy become match_points
    shift move_to next_to to_edge to_corner align_to center scale rotate flip stretch stretch_to_fit_width
    stretch_to_fit_height scale_to_fit_width scale_to_fit_height rescale_to_fit set_x set_y set_z set_width set_height
    move_arc_center_to put_start_and_end_on scale_about_point rotate_about_origin apply_function apply_matrix
    apply_complex_function apply_points_function_about_point surround arrange arrange_in_grid arrange_submobjects
    space_out_submobjects set set_color set_fill set_stroke set_opacity set_style set_z_index set_color_by_gradient
    set_submobject_colors_by_gradient set_sheen set_sheen_direction set_shade_in_3d set_background_stroke
    set_fill_by_checkerboard set_fill_by_value set_color_by_t2c fade fade_to match_style match_color match_width
    match_height match_x match_y match_z
    set_points set_points_as_corners set_points_smoothly add_points_as_corners add_line_to add_smooth_curve_to
    add_cubic_bezier_curve_to add_quadratic_bezier_curve_to start_new_path close_path append_points append_vectorized_mobject
    make_smooth make_jagged reverse_points pointwise_become_partial get_subcurve
    get_center get_top get_bottom get_left get_right get_corner get_edge_center get_x get_y get_z get_start get_end
    get_start_and_end get_width get_height get_length get_angle get_slope get_unit_vector get_vector get_projection
    get_boundary_point get_critical_point get_center_of_mass get_midpoint get_arc_center get_vertices get_vertex_groups
    get_points get_all_points get_anchors get_color get_fill_color get_stroke_color get_fill_opacity get_stroke_opacity
    get_stroke_width get_tip get_tips get_family get_coord get_nth_curve_function point_from_proportion
    proportion_from_point point_at_angle add_tip has_tip pop_tips
    width height depth color fill_color stroke_color stroke_width fill_opacity stroke_opacity radius arc_center
    submobjects points n_points_per_curve z_index font_size text chars lines tip
    add_updater remove_updater clear_updaters suspend_updating resume_updating update add_to_back insert sort shuffle
    invert split get_group_class
    get_value set_value increment_value tracker number
    plot plot_line_graph plot_parametric_curve plot_implicit_curve plot_polar_graph plot_surface plot_antiderivative_graph
    plot_derivative_graph c2p p2c coords_to_point point_to_coords i2gp input_to_graph_point input_to_graph_coords
    get_graph_label get_area get_riemann_rectangles get_vertical_line get_horizontal_line get_vertical_lines_to_graph
    get_lines_to_point get_T_label get_secant_slope_group slope_of_tangent angle_of_tangent get_x_axis get_y_axis get_z_axis
    get_axes get_axis get_origin get_axis_labels get_x_axis_label get_y_axis_label x_axis y_axis z_axis axes x_range y_range
    x_length y_length n2p p2n number_to_point point_to_number get_tick get_tick_marks ticks numbers add_numbers add_labels
    add_coordinates get_unit_size get_background_lines background_lines faded_lines prepare_for_nonlinear_transform
    polar_to_point pr2pt point_to_polar pt2pr underlying_function function t_range t_min t_max
    box label
    vertices edges add_vertices add_edges remove_vertices remove_edges change_layout
    get_rows get_columns get_cell get_entries get_highlighted_cell add_highlighted_cell get_horizontal_lines
    get_vertical_lines get_labels get_col_labels get_row_labels
    put_at_tip get_text get_direction get_field get_vector_field
    start_animation end_animation nudge fit_to_coordinate_system
    to_hex to_rgb to_rgba lighter darker interpolate invert
    append extend index count keys values items upper lower title capitalize strip join replace startswith endswith
    zfill isdigit isalpha isupper islower rjust ljust union intersection difference pop get
    pi e tau inf sin cos tan arcsin arccos arctan arctan2 asin acos atan atan2 sinh cosh tanh sqrt cbrt exp log log2 log10
    power square abs absolute sign floor ceil round clip minimum maximum mod fmod hypot radians degrees deg2rad rad2deg
    factorial comb perm gcd lcm isclose dist prod fabs trunc nan nan_to_num sinc heaviside
    array asarray zeros ones full eye identity empty arange linspace logspace geomspace meshgrid zeros_like ones_like
    concatenate stack vstack hstack column_stack append tile repeat reshape flatten ravel transpose T shape size ndim
    astype tolist sum mean median std var min max argmin argmax argsort sort unique cumsum cumprod diff roll flip
    where any all dot cross outer inner matmul linalg norm inv det eig solve float64 int64 real imag conj angle
    random seed uniform normal randint choice choices sample shuffle gauss triangular rand randn random_sample default_rng
    integers permutation
    """.split()
) | RATES

# What Manim's scenes already have beyond ATTRS. A script that names a field like one of these could then reach the real one.
# tests/test_kit.py compares this with Manim.
SCENE_PARTS = set(
    """
    add_mobjects_from_animations add_sound add_subcaption always_update_mobjects ambient_camera_rotation animations
    begin_animations camera_class camera_target check_interactive_embed_is_valid compile_animation_data compile_animations
    dearpygui_imported default_angled_camera_orientation_kwargs duration embed file_writer_settings foreground_mobjects
    get_attrs get_mobject_family_members get_moving_and_static_mobjects get_moving_mobjects get_restructured_mobject_list
    get_run_time get_time_progression get_top_level_mobjects interact interactive_embed interactive_mode
    is_current_animation_frozen_frame key_to_function_map last_t manager meshes mouse_drag_orbit_controls
    mouse_press_callbacks mouse_scroll_orbit_controls moving_mobjects next_section on_key_press on_key_release on_mouse_drag
    on_mouse_motion on_mouse_press on_mouse_scroll output_plan pause play_internal queue random_seed
    remove_fixed_in_frame_mobjects remove_fixed_orientation_mobjects remove_foreground_mobjects render renderer
    restructure_mobjects session_spec set_key_function set_to_default_angled_camera_orientation should_update_mobjects
    skip_animation_preview skip_animations static_mobjects stop_3dillusion_camera_rotation stop_condition time_progression
    update_meshes update_mobjects update_self update_to_time updaters validate_run_time wait_until widgets
    """.split()
)

NODES = (
    ast.Module, ast.ClassDef, ast.FunctionDef, ast.Lambda, ast.arguments, ast.arg, ast.Return, ast.Assign, ast.AugAssign,
    ast.AnnAssign, ast.For, ast.While, ast.If, ast.IfExp, ast.Expr, ast.Call, ast.keyword, ast.Name, ast.Attribute,
    ast.Subscript, ast.Slice, ast.Constant, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.List, ast.Tuple,
    ast.Dict, ast.Set, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.comprehension, ast.Starred,
    ast.JoinedStr, ast.FormattedValue, ast.Pass, ast.Break, ast.Continue, ast.Nonlocal,
    ast.operator, ast.unaryop, ast.boolop, ast.cmpop, ast.expr_context,
)  # fmt: skip


class Rejected(Exception):
    """The script is outside the language. The message is written for the model."""


def _imports_ok(node: ast.stmt) -> bool:
    if isinstance(node, ast.ImportFrom):
        return node.module == "manim" and node.level == 0 and [a.name for a in node.names] == ["*"]
    if isinstance(node, ast.Import):
        return all((a.asname or a.name) in MODULES and MODULES[a.asname or a.name] == a.name for a in node.names)
    return False


def check(code: str) -> ast.Module:
    """Return the tree to run, with imports dropped, or raise Rejected."""
    if len(code) > MAX_CHARS:
        raise Rejected(f"The script is too long. Keep it under {MAX_CHARS} characters.")
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as e:
        raise Rejected(f"Syntax error: {e}") from None

    # Imports are only allowed at the top and never run: stage.py hands the script its names.
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)) and not _imports_ok(node):
            raise Rejected("Only 'from manim import *', 'import numpy as np', 'import math' and 'import random' work.")
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]

    # The page and the film share one background, so attempts to change it are ignored.
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            node.body = [n for n in node.body if not _sets_background(n)] or [ast.Pass(lineno=1, col_offset=0)]

    nodes = list(ast.walk(tree))
    if len(nodes) > MAX_NODES:
        raise Rejected("The script does too much. Make it shorter.")

    scenes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    if len(scenes) != 1 or sum(isinstance(n, ast.ClassDef) for n in nodes) != 1:
        raise Rejected("Write exactly one class, at the top level.")
    scene = scenes[0]
    if len(scene.bases) != 1 or scene.keywords or not (isinstance(scene.bases[0], ast.Name) and scene.bases[0].id in SCENES):
        raise Rejected("The class must extend Scene, MovingCameraScene or ThreeDScene.")
    # A common slip that is safe to put right: moving the camera needs the scene that can.
    if scene.bases[0].id == "Scene" and any(isinstance(n, ast.Attribute) and ast.unparse(n) == "self.camera.frame" for n in nodes):
        scene.bases[0].id = "MovingCameraScene"
    methods = [n for n in scene.body if isinstance(n, ast.FunctionDef)]
    if "construct" not in {m.name for m in methods}:
        raise Rejected("The class needs a construct(self) method.")

    # f(x, /, self) would hide who comes first.
    if any(isinstance(n, ast.arguments) and n.posonlyargs for n in nodes):
        raise Rejected("Write parameters without '/'.")
    # "self" always means the scene, so helpers and fields defined on it are safe to use by name.
    selves = {id(m.args.args[0]) for m in methods if m.args.args and m.args.args[0].arg == "self"}
    own = {m.name for m in methods}
    bound = {scene.name}
    for n in nodes:
        if isinstance(n, ast.FunctionDef):
            bound.add(n.name)
        elif isinstance(n, ast.arg):
            if n.arg == "self" and id(n) not in selves:
                raise Rejected("Only methods of the scene may take 'self'.")
            bound.add(n.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            if n.id == "self":
                raise Rejected("Do not reassign 'self'.")
            bound.add(n.id)
        elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and _is_self(n.value):
            own.add(n.attr)

    if taken := own & SCENE_PARTS:
        raise Rejected(f"'{min(taken)}' is already part of the scene. Use another name.")

    # A method must only ever be called through self. Called any other way, "self" could be numpy, and self.load its loader.
    outside = [n for n in scene.body if not isinstance(n, ast.FunctionDef)]
    outside += [part for m in methods for part in (m.args, m.returns) if part]
    loose = {id(n) for part in outside for n in ast.walk(part) if isinstance(n, ast.Name) and n.id in own}

    called = {id(n.func) for n in nodes if isinstance(n, ast.Call)}
    for n in nodes:
        line = getattr(n, "lineno", 0)
        if id(n) in loose or (isinstance(n, ast.Name) and n.id == scene.name):
            raise Rejected(f"Line {line}: call methods through self, inside construct.")
        # Names given as strings would never be looked at.
        if (isinstance(n, ast.keyword) and n.arg is None) or (isinstance(n, ast.Dict) and None in n.keys):
            raise Rejected(f"Line {line}: write the arguments out instead of using **.")
        if isinstance(n, ast.Attribute) and n.attr == "set" and id(n) not in called:
            raise Rejected(f"Line {line}: call .set(...) directly.")
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "set":
            if odd := [k.arg for k in n.keywords if k.arg and k.arg not in ATTRS]:
                raise Rejected(f"Line {line}: set({odd[0]}=...) is not available.")
        if not isinstance(n, NODES):
            raise Rejected(f"Line {line}: '{type(n).__name__}' is not available here.")
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.decorator_list:
            raise Rejected(f"Line {line}: decorators are not available.")
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in NAMES and n.id not in bound:
            raise Rejected(f"Line {line}: '{n.id}' is not available.")
        if isinstance(n, ast.Attribute) and n.attr not in ATTRS and not (_is_self(n.value) and n.attr in own):
            raise Rejected(f"Line {line}: '.{n.attr}' is not available.")
        for name in _identifiers(n):
            # A plain local such as _x is harmless. Anything reached through an object, or with two underscores, is not.
            local = isinstance(n, (ast.Name, ast.arg)) and not name.startswith("__") and name in bound
            if name.startswith("_") and name != "_" and not local:
                raise Rejected(f"Line {line}: names may not start with an underscore.")
        if isinstance(n, ast.Constant):
            if isinstance(n.value, (bytes, complex)) or n.value is Ellipsis:
                raise Rejected(f"Line {line}: that kind of value is not available.")
            if isinstance(n.value, (int, float)) and abs(n.value) > MAX_NUMBER:
                raise Rejected(f"Line {line}: keep numbers under {MAX_NUMBER}.")
    return tree


def _sets_background(node: ast.stmt) -> bool:
    return isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) in (
        "self.camera.background_color",
        "config.background_color",
    )


def _is_self(node: ast.AST) -> bool:
    return isinstance(node, ast.Name) and node.id == "self"


def _identifiers(n: ast.AST) -> list[str]:
    if isinstance(n, ast.Name):
        return [n.id]
    if isinstance(n, ast.Attribute):
        return [n.attr]
    if isinstance(n, ast.arg):
        return [n.arg]
    if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
        return [n.name]
    if isinstance(n, ast.keyword):
        return [n.arg or ""]
    if isinstance(n, ast.Nonlocal):
        return n.names
    return []
