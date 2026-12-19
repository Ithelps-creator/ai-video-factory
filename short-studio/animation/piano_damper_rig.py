"""Schematic grand-piano action and a matched damping comparison."""
import math

from lockstitch_rig import line, shade, shape, track

STEEL = "#f0bf72"
FELT = "#e95d66"
IVORY = "#f3e9cc"

BEATS = ("hook", "lift", "strike", "ring", "damp", "sustain", "compare")
LABELS = ("The disappearing note", "Lift the felt", "Strike and rebound",
          "String rings", "Felt meets string", "Sustain holds it open", "With and without sustain")


def string_profile(length, amp, onset, decay_after):
    points = [(length*j/32, amp*math.sin(math.pi*j/32)) for j in range(33)]
    # Two nonnegative excursions draw the signed motion around the rest line.
    sign = 1 if amp > 0 else -1
    positions = [(i/40, 0 if i/40 < onset else
                  sign*math.sin(i*.81)*math.exp(-max(0, i/40-decay_after)*20)) for i in range(41)]
    return points, {"sy": track([(t,max(.01,value)) for t,value in positions]),
                    "o": track([(t,min(1,max(0,value)*12)) for t,value in positions])}


def action(scene, *, suffix="", dy=0, mode):
    def id(name):
        return name + suffix

    nodes = scene["nodes"]
    sy = 447 + dy
    small = suffix != ""
    x0, x1 = 73, 467
    nodes.append(shape(id("bed"), "r", 270, sy+15, [450, 175 if small else 254],
                       shade("#212437", "#141d2f", -110, 130)))
    for x in (x0, x1):
        nodes.append(shape(id(f"pin{x}"), "e", x, sy, [12, 12], "#7494a3"))
    nodes.append(line(id("rest"), [(x0,sy),(x1,sy)], "#b39872", 3))
    onset = .44 if mode == "strike" else 2 if mode == "lift" else 0
    decay = .42 if mode in {"hook", "damp", "closed"} else 1
    nodes.append({"id":id("wire"),"kind":"g","at":[x0,sy]})
    for direction in (-1,1):
        points, vibration = string_profile(x1-x0, direction*(29 if small else 35), onset, decay)
        nodes.append(line(id(f"travel{direction}"), points, STEEL, 6, keys=vibration,parent=id("wire")))
    closed, open_ = sy-24, sy-80
    position = {
        "hook": [(0,open_),(.3,open_),(.44,closed),(1,closed)],
        "lift": [(0,closed),(.22,closed),(.64,open_),(1,open_)],
        "strike": [(0,open_),(1,open_)],
        "ring": [(0,open_),(1,open_)],
        "damp": [(0,open_),(.3,open_),(.44,closed),(1,closed)],
        "sustain": [(0,open_),(1,open_)],
        "closed": [(0,open_),(.3,open_),(.44,closed),(1,closed)],
        "pedaled": [(0,open_),(1,open_)],
    }[mode]
    nodes.extend([
        {"id": id("damper"), "kind": "g", "at": [202,position[0][1]], "keys":{"y":track(position)}},
        shape(id("stem"), "r", 0, -27, [9,61], "#a1b2b8", parent=id("damper")),
        shape(id("felt"), "p", 0, 0, [-34,-12,34,-12,26,24,-26,24], FELT, parent=id("damper")),
        line(id("cap"), [(-35,-12),(35,-12)], "#f6a0a0", 5, parent=id("damper")),
    ])
    if not small:
        top = sy+11
        bottom = sy+85
        hammer = [(0,bottom),(.31,bottom),(.44,top),(.58,bottom),(1,bottom)] if mode == "strike" else [(0,bottom),(1,bottom)]
        nodes.extend([
            {"id": id("hammer"), "kind": "g", "at": [360, bottom], "keys":{"y":track(hammer)}},
            shape(id("shank"), "r", 0, 22, [10,48], "#9b7559", parent=id("hammer")),
            shape(id("head"), "e", 0, 0, [24,11], IVORY, parent=id("hammer")),
        ])
        rest_key = 612
        key_pos = {
            "lift": [(0,rest_key),(.2,rest_key),(.58,rest_key+34),(1,rest_key+34)],
            "strike": [(0,rest_key+34),(1,rest_key+34)],
            "ring": [(0,rest_key+34),(1,rest_key+34)],
        }.get(mode, [(0,rest_key+34),(.3,rest_key+34),(.66,rest_key),(1,rest_key)])
        nodes.extend([
            shape("keycase", "r", 270, 642, [446,70], "#0e1828"),
            shape("key", "r", 187, key_pos[0][1], [232,28], IVORY, keys={"y":track(key_pos)}),
        ])
        if mode == "sustain":
            nodes.append(shape("pedal", "p", 385, 641,
                               [-54,-7,47,-7,54,-2,54,9,-54,9], "#bb895e",
                               keys={"a":track([(0,0),(.28,13),(1,13)])}))
    subject = ("damper" if mode in {"hook","lift","damp","closed"} else "hammer" if mode == "strike"
               else "wire")
    scene["subjects"].append(id(subject))


def scene_book():
    scenes = []
    for i, (mode, label) in enumerate(zip(BEATS,LABELS), 1):
        scene = {"index": i, "name": label, "background": shade("#393650","#162638",150,775),
                 "nodes": [], "subjects": []}
        if mode == "compare":
            action(scene, suffix="A", dy=-130, mode="closed")
            action(scene, suffix="B", dy=109, mode="pedaled")
        else:
            action(scene, mode=mode)
        scenes.append(scene)
    return {"scenes": scenes}
