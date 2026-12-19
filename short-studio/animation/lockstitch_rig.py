"""Deterministic cutaway of one rotary-hook lockstitch cycle."""
import math

GOLD = "#ffd477"
CYAN = "#67e9e1"
STEEL = "#b4c9d3"
DARK = "#172a3c"


def shade(first, last, top, bottom):
    return {"kind": "linear", "from": [0, top], "to": [0, bottom],
            "stops": [{"offset": 0, "color": first}, {"offset": 1, "color": last}]}


def shape(name, kind, x, y, geometry, color, *, edge=False, width=5, **extras):
    paint = {"edge": color, "sw": width} if edge else {"color": color}
    return {"id": name, "kind": kind, "at": [x, y], "geom": geometry, **paint, **extras}


def line(name, points, color, width, **extras):
    return shape(name, "l", 0, 0, [v for point in points for v in point], color,
                 edge=True, width=width, **extras)


def track(values):
    return [[time, value, 1] for time, value in values]


def point_track(points):
    return {axis: track([(time, point[i]) for time, point in points])
            for i, axis in enumerate(("x", "y"))}


def thread(scene, name, poses, color, width):
    """Interpolate connected thread vertices. Adjacent spans share the same anchor."""
    for i, point in enumerate(poses[0][1]):
        anchor = f"{name}{i}"
        scene["nodes"].append({"id": anchor, "kind": "g", "at": list(point),
                               "keys": point_track([(time, path[i]) for time, path in poses])})
        if i:
            scene["links"].append({"from": {"id": f"{name}{i-1}"}, "to": {"id": anchor},
                                   "layer": "front", "color": color, "width": width})


def circle_point(angle, radius=101):
    return (round(270 + radius * math.cos(angle), 2), round(506 + radius * math.sin(angle), 2))


def wrap_path(angle, eye_y):
    outer = [circle_point(math.radians(-101 + (angle + 101)*k/12)) for k in range(13)]
    inner = [circle_point(math.radians(-101 + (angle + 101)*k/12), 93) for k in range(11, -1, -1)]
    return [(251, eye_y), *outer, *inner, (286, 317)]


def scene_book():
    return {"scenes": [cutaway(i) for i in range(1, 8)]}


def cutaway(i):
    scene = {"index": i, "name": (
        "Two threads", "Needle rises", "Hook catches", "Around the case",
        "Release", "Take-up", "The lock")[i-1],
        "background": shade("#233b50", "#101c32", 185, 825),
        "nodes": [], "links": [], "subjects": []}
    nodes = scene["nodes"]
    nodes.extend([
        shape("bay", "r", 270, 481, [456, 385], shade("#101929", "#1a3048", -190, 190)),
        shape("bayrim", "r", 270, 481, [456, 385], "#496378", edge=True, width=3),
        shape("plate", "r", 270, 374, [461, 14], shade("#95b4c5", "#3e5e75", -7, 7)),
        shape("upperCloth", "r", 270, 337, [424, 23], shade("#a74e53", "#6c2e46", -11, 11)),
        shape("lowerCloth", "r", 270, 360, [424, 23], shade("#74354f", "#471e37", -11, 11)),
    ])
    for y, color in ((328, "#d07775"), (350, "#9d5765"), (369, "#a15a70")):
        nodes.append(line(f"selvedge{y}", [(61, y), (479, y)], color, 2))
    for x in (70, 470):
        for y in (415, 636):
            nodes.append(shape(f"bolt{x}_{y}", "e", x, y, [7, 7], "#506a7b"))

    if i < 7:
        nodes.extend([
            shape("hookRace", "e", 270, 506, [111, 111], shade("#52778c", "#1a3247", -111, 111)),
            shape("raceLip", "e", 270, 506, [105, 105], "#92adb5", edge=True, width=3),
            shape("bobbinCase", "e", 270, 506, [82, 82], shade("#96b3bd", "#324d65", -82, 82)),
            shape("caseWindow", "e", 270, 506, [62, 62], "#182d42"),
            shape("winding", "e", 270, 506, [49, 49], shade("#80f2df", "#207e88", -49, 49)),
            shape("hub", "e", 270, 506, [23, 23], DARK),
            shape("hubRim", "e", 270, 506, [29, 29], "#abe5dd", edge=True, width=3),
            shape("caseNotch", "r", 270, 587, [37, 8], "#95acb4"),
        ])
    if i <= 5:
        travel = {
            1: [(0, 174), (.15, 174), (.8, 344), (1, 344)],
            2: [(0, 344), (.18, 360), (.62, 333), (1, 333)],
            3: [(0, 333), (.52, 333), (.9, 275), (1, 275)],
            4: [(0, 275), (.7, 219), (1, 219)],
            5: [(0, 219), (1, 219)],
        }[i]
        nodes.extend([
            shape("needle", "p", 251, travel[0][1], [-12,-124,12,-124,12,31,0,66,-12,31],
                  shade("#faf6e8", "#708d9e", -124, 66), keys={"y": track(travel)}),
            shape("eye", "e", 0, 43, [4, 7], DARK, parent="needle"),
        ])
        if i < 4:
            scene["subjects"].append("needle")
    if 3 <= i <= 5:
        angles = {
            3: [(0, -166), (.7, -101), (1, -101)],
            4: [(step/24, -101+329*step/24) for step in range(25)],
            5: [(0, 228), (.75, 285), (1, 285)],
        }[i]
        nodes.extend([
            {"id": "hook", "kind": "g", "at": [270, 506], "keys": {"a": track(angles)}},
            shape("hookTip", "p", 0, 0, [101,0,108,27,100,52,81,73,65,78,88,49,92,32],
                  STEEL, parent="hook"),
        ])
        scene["subjects"].append("hook")
    if i <= 3:
        loop = {
            1: [(0, [(251, 217), (251, 217), (255, 221), (256, 223), (286, 317)]),
                (1, [(251, 387), (251, 395), (259, 397), (268, 389), (286, 317)])],
            2: [(0, [(251, 387), (251, 395), (259, 397), (268, 389), (286, 317)]),
                (.18, [(251, 403), (251, 408), (258, 409), (269, 398), (286, 317)]),
                (1, [(251, 376), (248, 397), (251, 407), (270, 407), (286, 317)])],
            3: [(0, [(251, 376), (248, 397), (251, 407), (270, 407), (286, 317)]),
                (.7, [(251, 351), (246, 394), circle_point(math.radians(-101)), (270, 407), (286, 317)]),
                (1, [(251, 318), (244, 393), circle_point(math.radians(-101)), (274, 413), (286, 317)])],
        }[i]
        thread(scene, "upper", [(t, [(156, 215), (222, 226), *path]) for t, path in loop], GOLD, 7)
    elif i == 4:
        # A growing open loop follows the hook around the stationary case.
        poses = []
        for t, angle in angles:
            # The held loop runs out along one face and returns along the other.
            progress = min(1, t/.7)
            eye_y = 318 - 56*progress**2*(3-2*progress)
            poses.append((t, [(156,215),(222,226),*wrap_path(angle, eye_y)]))
        thread(scene, "wrap", poses, GOLD, 6)
    elif i in (5, 6):
        loose = [(251, 319), (220, 401), (211, 478), (240, 505), (309, 505),
                 (335, 466), (317, 404), (286, 317)]
        tight = [(251, 319), (248, 331), (253, 342), (270, 352), (284, 350),
                 (289, 340), (288, 327), (286, 317)]
        if i == 5:
            # Cut to the loop in front of the case after it clears the hook.
            # Keep the left and right legs ordered throughout the release.
            supply = [(156,215),(222,226),(251,262)]
            cleared = [(251,319),(185,403),(164,522),(198,589),
                       (335,589),(375,522),(354,403),(286,317)]
            poses = [(0,[*supply,*cleared]), (1,[*supply,*loose])]
        else:
            poses = [(0, loose), (1, tight)]
        thread(scene, "release", poses, GOLD, 7)
        if i == 6:
            nodes.extend([
                shape("lever", "p", 140, 269, [-30,-9,61,-9,73,0,61,9,-30,9], STEEL,
                      keys={"y": track([(0,269),(1,173)])}),
                shape("levereye", "e", 58, 0, [6,6], DARK, parent="lever"),
            ])
            thread(scene, "supply", [(0, [(116,201),(198,269),(251,319)]),
                                     (1, [(116,201),(198,173),(251,319)])], GOLD, 7)
            scene["subjects"].append("lever")
    if i < 7:
        exit_y = 349 if i >= 6 else 376
        thread(scene, "lower", [(0, [(293,483),(318,454),(288,420),(286,376)]),
                                (1, [(293,483),(318,454),(288,420),(286,exit_y)])], CYAN, 6)
    else:
        # Enlarged section of the sewn stack. The two traces visibly interlink.
        nodes.clear()
        nodes.append({"id": "sample", "kind": "g", "at": [0, 0],
                      "keys": {"x": track([(0,0),(.52,0),(.92,-74),(1,-74)])}})
        nodes.append(shape("sectionTop", "r", 270, 482, [425, 88],
                           shade("#a74e53","#6c2e46",-44,44), parent="sample"))
        nodes.append(shape("sectionLower", "r", 270, 570, [425, 88],
                           shade("#74354f","#471e37",-44,44), parent="sample"))
        for n, x in enumerate((137, 270, 403)):
            lower = [(x-66,619),(x-25,619),(x-14,588),(x-12,547),(x,521),
                     (x+12,547),(x+14,588),(x+26,619),(x+66,619)]
            upper = [(x-66,429),(x-25,429),(x-13,462),(x-10,504),(x+4,532),
                     (x+19,505),(x+20,466),(x+26,429),(x+66,429)]
            nodes.append(line(f"lowerstitch{n}", lower, CYAN, 12, parent="sample"))
            if n == 1:
                # The middle loop shortens around the lower thread, while
                # both neighboring stitches hold their final profile.
                slack = [(px + (8 if j in (3, 4, 5) else 0),
                          py + (48 if j == 4 else 24 if j in (3, 5) else 0))
                         for j, (px, py) in enumerate(upper)]
                fed = [(x-74, y) for x, y in upper]
                thread(scene, "lock", [(0, slack), (.52, upper), (.92, fed), (1, fed)], GOLD, 12)
                continue
            nodes.append(line(f"upperstitch{n}", upper, GOLD, 12, parent="sample"))
        scene["subjects"].append("sample")
    return scene
