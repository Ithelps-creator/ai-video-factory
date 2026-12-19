"""Convert grounded narration and scene directions into editorial shot settings."""
from itertools import combinations
from math import asin, atan, hypot, isclose, radians, sin, tan
import re

PORTRAIT_ASPECT = 9 / 16
WATER_REFRACTIVE_INDEX = 1.333
GLASS_REFRACTIVE_INDEX = 1.50

# Exclude framing and generic presentation language from similarity.
STOP = set("""a an the of with in from for and to showing show detailed detail wide close closeup
 shot view image photo aerial on cinematic documentary historical high low medium perspective
 scene place ancient look concept illustration architecture environment""".split())

FRAMES = {
    "establish": ("very wide geographic view; subject small in its setting", [1.035, 1.085, -8, 7], "locate the subject"),
    "detail": ("tight macro detail of one narrated feature; fill the frame, shallow background", [1.045, 1.095, 2, -5], "isolate a narrated detail"),
    "explain": ("clean side profile or section that isolates the narrated mechanism; simple dark background", [1.045, 1.05, 0, 0], "make the mechanism legible"),
    "compare": ("neutral orthogonal view with visual room to compare the narrated subjects", [1.04, 1.04, 0, 0], "support the narrated comparison"),
    "observe": ("medium observational view of the narrated subject in context", [1.08, 1.045, -9, 5], "show the process in context"),
    "resolve": ("wide observational view with the narrated outcome visible in context", [1.085, 1.04, 4, -5], "locate the outcome"),
}


def terms(text):
    return {w.rstrip("s") for w in re.findall(r"[a-z]+",text.lower()) if w not in STOP and len(w)>2}


def overlap(a,b):
    return len(a & b)/max(1,len(a | b))


def repeated_briefs(scenes, motion):
    """Flag repeated briefs and procedural effects anywhere in the storyboard."""
    profiles = [
        (shot_id, terms(scene["image"]), terms(scene["narration"]))
        for shot_id, scene in zip(motion, scenes, strict=True)
    ]
    findings = []
    for (first, image_a, line_a), (second, image_b, line_b) in combinations(profiles, 2):
        image_score = overlap(image_a, image_b)
        narration_score = overlap(line_a, line_b)
        shared_image = image_a & image_b
        shared_line = line_a & line_b
        first_motion, second_motion = motion[first], motion[second]
        first_procedural = first_motion.get("background") == "procedural"
        second_procedural = second_motion.get("background") == "procedural"
        effect = first_motion.get("effect")
        finding = {}
        if first_procedural and second_procedural and effect and effect == second_motion.get("effect"):
            finding["effect"] = effect
        if not (first_procedural or second_procedural) and image_score >= .42 and len(shared_image) >= 3:
            finding["image"] = {"overlap": round(image_score, 3), "sharedTerms": sorted(shared_image)}
        if narration_score >= .48 and len(shared_line) >= 3:
            finding["narration"] = {"overlap": round(narration_score, 3), "sharedTerms": sorted(shared_line)}
        if finding:
            findings.append({"pair": [first, second], **finding})
    return findings


def inspect_scenes(scenes):
    decisions=[]
    previous=None
    for index, scene in enumerate(scenes):
        line, label, image = (scene[k] for k in ("narration","label","image"))
        mode=scene["motion"]
        content=terms(line+" "+label)
        prompt_terms=terms(image)
        if index==0:
            role="establish"
        elif mode=="compare":
            role="compare"
        elif re.search(r"\b(tiny|minute|surface|texture|droplets?|crystals?|particles?|cross.section)\b",line,re.I):
            role="detail"
        elif mode in {"flow","route","structure","timeline"}:
            role="explain"
        elif index==len(scenes)-1:
            role="resolve"
        else:
            role="observe"
        similar_prompt=bool(previous and overlap(prompt_terms,previous["prompt_terms"])>=.42)
        repeated=bool(previous and (
            similar_prompt
            or overlap(content,previous["content"])>=.48
            or role==previous["role"]))
        if repeated:
            role=next(r for r in (("detail","explain","observe") if role!="compare" else ("compare","explain"))
                      if r!=previous["role"])
        framing,camera,purpose=FRAMES[role]
        if similar_prompt:
            brief=f"{label}. {line}"
        else:
            brief=f"{image}. {label}"
        prompt=f"{framing}. {brief.rstrip('. ')}. Depict only supported subjects; no extra events, symbols or text."
        chosen={"role":role,"purpose":purpose,"beat":line,"prompt":prompt,"camera":camera,
                "blendMs": 0 if role in {"detail","compare","explain"} or repeated else 170,
                "revisedAdjacent":repeated}
        decisions.append(chosen)
        previous={"role":role,"content":content,"prompt_terms":prompt_terms}
    return decisions


def visual_similarity(first, second):
    """Small luminance signatures detect close compositions, not semantic duplicates."""
    import numpy as np
    from PIL import Image

    def thumbnail(path):
        with Image.open(path) as pic:
            return np.asarray(pic.convert("L").resize((16,24),Image.Resampling.LANCZOS),dtype=float)/255
    a,b=thumbnail(first),thumbnail(second)
    return float(np.mean(np.abs(a-b)))


def validate_process(process):
    """Bound procedural geometry and work before it reaches the render timeline."""
    def pair(value, maximum=1):
        return (isinstance(value, (list, tuple)) and len(value) == 2 and all(
            type(number) in (int, float) and 0 <= number <= maximum for number in value
        ))

    setting = process["setting"]
    if setting == "drink-and-sleep":
        start, end = process["timing"]
        if not (0 <= start <= end - .30 < end <= 1
                and start + .14 <= process["sleepAt"] <= end - .16
                and process["cue"] in {"drinks", "drank"}
                and process["sleepCue"] in {"falls", "falling", "fell"}
                and type(process["oneEye"]) is bool and "streams" not in process):
            raise ValueError("Drinking and falling asleep need ordered action cues")
        return
    if setting == "human-to-swine":
        start, end = process["timing"]
        if not (0 <= start <= end - .34 < end <= 1
                and process["cue"] in {"turns", "turned", "transforms", "transformed"}
                and ("resultCue" not in process or process["resultCue"] in {"pigs", "swine"})
                and "streams" not in process):
            raise ValueError("A character transformation needs a bounded action cue")
        return
    if setting == "dog-recognition":
        start, end = process["timing"]
        if not (0 <= start <= end - .44 < end <= 1
                and start + .16 <= process["recognitionAt"] <= end - .20
                and process["cue"] in {"recognises", "recognised", "recognizes", "recognized"}
                and "streams" not in process):
            raise ValueError("Dog recognition needs a bounded recognition cue")
        return
    if setting == "trail-traverse":
        start, end = process["timing"]
        if not (0 <= start <= end - .34 < end <= 1
                and re.fullmatch(r"walk(?:s|ed)?|hik(?:e|es|ed)|climb(?:s|ed)?|travel(?:s|led|ed)?", process["cue"])
                and "streams" not in process):
            raise ValueError("A trail traverse needs a bounded travel cue")
        return
    if setting == "freezing-front":
        start, end = process["timing"]
        if not (0 <= start <= end - .34 < end <= 1
                and process["direction"] in {"surface", "bed", "compare"}
                and process["cue"] in {"freeze", "freezes", "freezing", "froze", "frozen"}
                and "streams" not in process):
            raise ValueError("A freezing front needs a direction and bounded freezing cue")
        return
    if setting == "sea-voyage":
        start, end = process["timing"]
        cue = process["cue"]
        landfall = process.get("landfall", False)
        departure = process.get("departure", False)
        boarding = process.get("boarding", False)
        fleet = process.get("fleetSize")
        if "fleetSize" in process:
            valid_cue = (type(fleet) is int and 2 <= fleet <= 12 and cue == "homebound"
                         and not (departure or landfall or boarding or "stormCue" in process))
        elif boarding:
            valid_cue = cue in {"embark", "embarks", "embarked", "board", "boards", "boarded"} and "stormCue" not in process
        elif departure:
            valid_cue = cue in {"leave", "leaves", "left", "depart", "departs", "departed"} and "stormCue" not in process
        elif landfall:
            valid_cue = cue in {"shore", "coast", "harbor", "harbour", "island"} and "stormCue" not in process
        elif cue == "course":
            valid_cue = "stormCue" in process and .25 <= process.get("courseAt", 0) <= .84
        else:
            valid_cue = cue in {"sail", "sails", "sailed", "sets", "set"}
        if not (0 <= start <= end - .34 < end <= 1
                and type(landfall) is bool and type(departure) is bool
                and type(boarding) is bool and sum((landfall, departure, boarding)) <= 1 and valid_cue
                and ("coastLayout" not in process or (departure and process["coastLayout"] == "headlands"))
                and ("courseAt" in process) == (cue == "course")
                and ("stormCue" not in process or (
                    process["stormCue"] in {"storm", "storms", "stormy"}
                    and .15 <= process.get("stormAt", 0) <= .85
                ))
                and "streams" not in process):
            raise ValueError("A sea voyage needs a bounded sailing cue")
        return
    if setting == "optics":
        target = process["target"]
        rays = process["rays"]
        glass = target["material"] == "glass-slab"
        fiber = target["material"] == "optical-fiber"
        lens = target["material"] == "converging-lens"
        diverging = target["material"] == "diverging-lens"
        start, end = process["timing"]
        if not (
            target["material"] in {
                "droplets", "mirror", "water-surface", "glass-slab",
                "converging-lens", "diverging-lens", "optical-fiber",
            }
            and pair(target["position"])
            and ("revealRadius" not in target or (
                target["material"] == "droplets"
                and type(target["revealRadius"]) in (int, float)
                and .06 <= target["revealRadius"] <= .27
            ))
            and "streams" not in process
            and 1 <= len(rays) <= 8
            and all(len(ray) == (5 if fiber else 4 if glass else 3) and all(pair(point) for point in ray)
                    and all(first != second for first, second in zip(ray, ray[1:]))
                    for ray in rays)
            and 0 <= start <= end - .34 < end <= 1
            and ("cue" not in process or re.fullmatch(r"[a-z]+", process["cue"]))
        ):
            raise ValueError("Invalid optical target, rays or timing")
        interface_action = process.get("interfaceAction")
        if interface_action is not None and target["material"] != "water-surface":
            raise ValueError("An underwater ray needs a water surface")
        if lens:
            x, axis = target["position"]
            focus = rays[0][2]
            heights = [ray[1][1] for ray in rays]
            if not (
                len(rays) == 3 and heights[0] < axis == heights[1] < heights[2]
                and all(origin[0] == rays[0][0][0] < x == entry[0] < focus[0]
                        and origin[1] == entry[1] and exit_point == focus
                        and abs(entry[1] - axis) <= .10
                        for origin, entry, exit_point in rays)
                and focus[1] == axis
                and focus[0] + .25 * (focus[0] - x) <= .96
                and .15 <= x <= .75 and .18 <= axis <= .78
            ):
                raise ValueError("A converging lens needs three parallel rays and an axial focus")
        if diverging:
            x, axis = target["position"]
            focus_x = target.get("virtualFocusX")
            heights = [entry[1] for _, entry, _ in rays]
            if not (
                type(focus_x) in (int, float) and .12 <= focus_x <= x - .12
                and .28 <= x <= .72 and .26 <= axis <= .72
                and len(rays) == 3 and heights[0] < axis == heights[1] < heights[2]
                and all(
                    origin[0] == rays[0][0][0] < focus_x < x == entry[0] < exit_point[0] <= .95
                    and origin[1] == entry[1] and abs(entry[1] - axis) <= .10
                    and abs(exit_point[1] - axis) <= .24
                    and isclose(
                        (exit_point[1] - entry[1]) * (x - focus_x),
                        (entry[1] - axis) * (exit_point[0] - x),
                        abs_tol=1e-9,
                    )
                    for origin, entry, exit_point in rays
                )
            ):
                raise ValueError("A diverging lens needs parallel rays with one backward axial focus")
        elif "virtualFocusX" in target:
            raise ValueError("A virtual focus requires a diverging lens")
        if "focusCue" in process and not (lens and process["focusCue"] == "focus"):
            raise ValueError("A focus cue requires a converging lens")
        if "focusTravel" in process and not (
            lens and type(process["focusTravel"]) in (int, float)
            and .38 <= process["focusTravel"] <= .88
        ):
            raise ValueError("A lens needs enough time before and after focus")
        if glass:
            if len(rays) != 1 or rays[0][1] != target["position"]:
                raise ValueError("A glass slab needs one ray through the entry point")
            (x0, y0), (x1, y1), (x2, y2), (x3, y3) = rays[0]
            if not (x0 < x1 < x2 < x3 and y0 < y1 < y2 < y3):
                raise ValueError("A glass slab needs three forward ray segments")
            incident = PORTRAIT_ASPECT * (x1 - x0) / (y1 - y0)
            internal = PORTRAIT_ASPECT * (x2 - x1) / (y2 - y1)
            emerging = PORTRAIT_ASPECT * (x3 - x2) / (y3 - y2)
            if not (isclose(incident, emerging, abs_tol=1e-6)
                    and isclose(sin(atan(incident)),
                                GLASS_REFRACTIVE_INDEX * sin(atan(internal)), abs_tol=1e-6)):
                raise ValueError("A glass slab needs refraction and parallel external rays")
        if fiber:
            ray = rays[0]
            _, axis = target["position"]
            (x0, y0), (x1, upper), (x2, lower), (x3, upper_again), (x4, y4) = ray
            if not (
                len(rays) == 1 and .06 <= x0 < x1 < x2 < x3 < x4 <= .94
                and .28 <= axis <= .66 and .01 <= axis - upper <= .025
                and upper == upper_again and isclose(lower - axis, axis - upper, abs_tol=1e-9)
                and upper < y0 < lower and upper < y4 < lower
            ):
                raise ValueError("A fiber ray needs three alternating wall contacts")
            slope = (lower - upper) / (x2 - x1)
            incidence_sine = PORTRAIT_ASPECT / hypot(PORTRAIT_ASPECT, slope)
            if incidence_sine <= 1.44 / 1.48 or not all(
                isclose((b[1] - a[1]) / (b[0] - a[0]), slope * (-1 if i % 2 == 0 else 1), abs_tol=1e-9)
                for i, (a, b) in enumerate(zip(ray, ray[1:]))
            ):
                raise ValueError("Fiber reflections need equal angles above the critical angle")
        if target["material"] == "water-surface":
            if len(rays) != 1 or rays[0][1] != target["position"]:
                raise ValueError("A water surface needs one ray through the interface target")
            (x0, y0), (x1, y1), (x2, y2) = rays[0]
            if interface_action is None:
                if not (y0 < y1 < y2 and x0 < x1 < x2):
                    raise ValueError("An air-to-water ray needs forward segments across the interface")
                incident_run = PORTRAIT_ASPECT * (x1 - x0)
                outgoing_run = PORTRAIT_ASPECT * (x2 - x1)
                incident_sine = incident_run / hypot(incident_run, y1 - y0)
                outgoing_sine = outgoing_run / hypot(outgoing_run, y2 - y1)
                if not isclose(incident_sine, WATER_REFRACTIVE_INDEX * outgoing_sine, abs_tol=1e-6):
                    raise ValueError("An air-to-water ray must obey Snell's law")
            if interface_action is not None:
                if not (y0 > y1 and x0 < x1 < x2):
                    raise ValueError("An underwater ray must reach the surface from below")
                incident_run = PORTRAIT_ASPECT * (x1 - x0)
                outgoing_run = PORTRAIT_ASPECT * (x2 - x1)
                transmitted_sine = (
                    WATER_REFRACTIVE_INDEX * incident_run / hypot(incident_run, y0 - y1)
                )
                outgoing_sine = outgoing_run / hypot(outgoing_run, y2 - y1)
                if interface_action == "emergence":
                    if not (y2 < y1 and 2 * x1 - x0 <= 1 and transmitted_sine < 1
                            and isclose(outgoing_sine, transmitted_sine, abs_tol=1e-6)):
                        raise ValueError("Emerging light needs bounded reflected and refracted paths")
                elif interface_action == "total-reflection":
                    if not (y2 > y1 and transmitted_sine > 1
                            and isclose(outgoing_sine, transmitted_sine / WATER_REFRACTIVE_INDEX,
                                        abs_tol=1e-6)):
                        raise ValueError("Total internal reflection needs equal angles above the critical angle")
                else:
                    raise ValueError("Unknown water interface action")
        if "wideView" in process:
            wide = process["wideView"]
            if not (
                target["material"] == "droplets" and "revealRadius" in target
                and pair(wide.get("light")) and pair(wide.get("cloud"))
                and .25 <= wide["cloud"][0] <= .75 and .2 <= wide["cloud"][1] <= .26
                and type(wide.get("at")) in (int, float) and .56 <= wide["at"] <= .86
                and re.fullmatch(r"[a-z]+", wide.get("cue", ""))
            ):
                raise ValueError("A wide optics view requires a visible cloud and a bounded cut")
    elif setting == "eccentric-cam":
        timing = process.get("timing")
        if not (
            "streams" not in process
            and pair(timing) and timing[1] - timing[0] >= .34
            and process.get("cue") in ("rotates", "turns")
        ):
            raise ValueError("An eccentric cam needs a bounded rotation cue")
    elif setting == "pendulum-comparison":
        timing = process.get("timing")
        if not (
            "streams" not in process
            and pair(timing) and timing[1] - timing[0] >= .34
            and process.get("cue") in ("release", "released")
        ):
            raise ValueError("A pendulum comparison needs a bounded release cue")
    elif setting == "rack-and-pinion":
        timing = process.get("timing")
        if not (
            "streams" not in process
            and pair(timing) and timing[1] - timing[0] >= .34
            and process.get("cue") in (
                "drive", "drives", "move", "moves", "push", "pushes", "makes", "turns", "rotates",
            )
        ):
            raise ValueError("A rack and pinion needs a bounded drive cue")
    elif setting == "pulley":
        timing = process.get("timing")
        view = process.get("view")
        if not (
            "streams" not in process
            and process.get("mount") in {"fixed", "movable", "redirected-movable", "comparison"}
            and pair(timing)
            and timing[1] - timing[0] >= .34
            and re.fullmatch(r"[a-z]+", process.get("cue", ""))
            and (
                (view is None and "forceCue" not in process)
                or (view == "strand-forces" and process["mount"] == "movable" and process.get("forceCue") == "half")
                or (view == "work-tradeoff" and process["mount"] == "redirected-movable" and "forceCue" not in process)
            )
        ):
            raise ValueError("A pulley needs a fixed or movable mount and a bounded pull cue")
    elif setting == "gear-pair":
        timing = process.get("timing")
        teeth = process.get("teeth")
        if not (
            "streams" not in process
            and isinstance(teeth, list) and len(teeth) == 2
            and all(type(count) is int and 12 <= count <= 36 for count in teeth)
            and process.get("illustration", "") in ("", "relative-size", "meshing", "tooth-count", "tradeoff")
            and (process.get("illustration") != "tradeoff" or teeth[0] < teeth[1])
            and ("torqueCue" not in process or (
                process.get("illustration") == "relative-size" and process["torqueCue"] == "torque"
                and teeth[0] != teeth[1]
            ))
            and pair(timing) and timing[1] - timing[0] >= .34
            and re.fullmatch(r"[a-z]+", process.get("cue", ""))
        ):
            raise ValueError("A gear pair needs two supported tooth counts and a bounded drive cue")
    elif setting == "lever":
        timing = process.get("timing")
        ratio = process.get("effortRatio")
        if not (
            "streams" not in process
            and type(ratio) is int and ratio in (1, 2)
            and pair(timing) and timing[1] - timing[0] >= .34
            and re.fullmatch(r"[a-z]+", process.get("cue", ""))
        ):
            raise ValueError("A lever needs a supported arm ratio and a bounded push cue")
    elif setting == "liquid-level":
        level = process.get("level", {})
        if not (
            "streams" not in process
            and pair(level.get("range"))
            and .448 <= level["range"][0] < level["range"][1] <= .584
            and pair(level.get("timing"))
            and level["timing"][1] - level["timing"][0] >= .34
            and re.fullmatch(r"[a-z]+", level.get("cue", ""))
        ):
            raise ValueError("A receding liquid surface needs a bounded level and cue")
    elif setting not in {
        "terrain", "surface", "sky", "macro", "channel", "water-route", "cooling",
        "droplet-comparison",
    }:
        raise ValueError("Unknown process setting")
    if setting == "cooling":
        cooling = process.get("cooling", {})
        if not (
            type(cooling.get("at")) in (int, float) and .08 <= cooling["at"] <= .92
            and re.fullmatch(r"[a-z]+", cooling.get("cue", ""))
        ):
            raise ValueError("Cooling requires a bounded threshold time and cue")
    if "terrainLight" in process and (setting not in {"terrain", "channel"} or not pair(process["terrainLight"])):
        raise ValueError("Terrain light must be a normalized position in a terrain or channel scene")
    if "cloudBank" in process:
        position = process["cloudBank"]
        if not (setting == "terrain" and pair(position)
                and .25 <= position[0] <= .75 and .2 <= position[1] <= .26):
            raise ValueError("A cloud bank must stay in the upper terrain sky")
    if setting not in {
        "optics", "liquid-level", "pulley", "lever", "gear-pair", "rack-and-pinion",
        "pendulum-comparison", "eccentric-cam",
    } and not 1 <= len(process["streams"]) <= 4:
        raise ValueError("A process scene needs one to four streams")
    for stream in process.get("streams", []):
        start, end = stream["timing"]
        parcel = stream.get("form") == "parcel"
        droplet = stream.get("form") == "droplet"
        cooling = stream.get("cooling", {})
        if not (
            len(stream["path"]) == 3 and all(pair(point) for point in stream["path"])
            and type(stream["count"]) is int and 1 <= stream["count"] <= 120
            and pair(stream["spread"]) and pair(stream["radii"], 108 if parcel or droplet else 28)
            and min(stream["radii"]) > 0
            and 0 <= start < end <= 1 and end - start >= .1
            and re.fullmatch(r"#[0-9a-fA-F]{6}", stream["color"])
            and type(stream["repeat"]) is bool
            and type(stream.get("startVisible", False)) is bool
            and 0 <= stream.get("transformAt", 0) < 1
            and ("cue" not in stream or (
                (not stream["repeat"] or (setting == "water-route" and "routeFill" in process))
                and re.fullmatch(r"[a-z]+", stream["cue"])
            ))
            and ("form" not in stream or (
                not stream["repeat"] and (
                    (parcel and not process.get("nuclei") and setting in {"terrain", "sky"}
                     and re.fullmatch(r"#[0-9a-fA-F]{6}", stream.get("colorEnd", "")))
                    or (droplet and setting in {"macro", "cooling", "droplet-comparison"}
                        and stream["count"] == 1 and (not process.get("nuclei") or (
                            setting == "macro" and stream["path"] == [stream["path"][0]] * 3
                            and stream["radii"][0] < stream["radii"][1]
                        )))
                    or (stream["form"] == "airflow" and not process.get("nuclei") and setting == "terrain"
                        and stream["path"][0][1] > stream["path"][1][1] > stream["path"][2][1])
                )
            ))
            and ("transformCue" not in stream or (
                parcel and re.fullmatch(r"[a-z]+", stream["transformCue"])
            ))
            and ("pressureArrows" not in stream or (
                parcel and type(stream["pressureArrows"]) is bool
                and stream["path"][0][1] > stream["path"][1][1] > stream["path"][2][1]
            ))
            and ("cooling" not in stream or (
                parcel and isinstance(cooling, dict)
                and type(cooling.get("at")) in (int, float)
                and stream.get("transformAt", 0) <= cooling["at"] <= .86
                and re.fullmatch(r"[a-z]+", cooling.get("cue", ""))
            ))
            and ("construction" not in stream or
                 (setting == "channel" and stream["construction"] in {
                     "arches", "pipe", "buried", "stone-lined", "open-masonry", "valley-pipe",
                 }))
        ):
            raise ValueError("Invalid process stream geometry, timing or appearance")
    constructions = [stream.get("construction") for stream in process.get("streams", [])]
    if "grade" in process:
        grade = process["grade"]
        streams = process.get("streams", [])
        if not (
            setting == "channel" and len(streams) == 1
            and constructions[0] in {None, "stone-lined"} and streams[0]["repeat"]
            and all(first[0] < second[0] and first[1] <= second[1]
                    for first, second in zip(streams[0]["path"], streams[0]["path"][1:]))
            and streams[0]["path"][2][1] - streams[0]["path"][0][1] >= .03
            and type(grade.get("at")) in (int, float) and 0 <= grade["at"] <= .85
            and re.fullmatch(r"[a-z]+", grade.get("cue", ""))
        ):
            raise ValueError("A grade guide requires a single descending channel")
    if "cutaway" in process:
        start, end = process["cutaway"]["timing"]
        if not (
            setting == "channel" and constructions == ["buried"]
            and process["streams"][0]["repeat"]
            and 0 <= start <= end - .34 < end <= 1
            and re.fullmatch(r"[a-z]+", process["cutaway"]["cue"])
        ):
            raise ValueError("A timed cutaway requires a single buried flow channel")
    if "flowRelease" in process:
        release = process["flowRelease"]
        streams = process.get("streams", [])
        if not (
            setting == "channel" and len(streams) == 2
            and all(stream["repeat"] and "construction" not in stream for stream in streams)
            and all(streams[0]["path"][i][0] == streams[1]["path"][i][0] for i in (0, 2))
            and streams[0]["path"][0][0] < streams[0]["path"][2][0]
            and type(release.get("at")) in (int, float) and .08 <= release["at"] <= .32
            and re.fullmatch(r"[a-z]+", release.get("cue", ""))
            and .68 >= streams[0]["timing"][1] - streams[0]["timing"][0]
            > streams[1]["timing"][1] - streams[1]["timing"][0]
        ):
            raise ValueError("A shared flow release requires two aligned streams with distinct travel times")
    if "valley-pipe" in constructions:
        if constructions != ["arches", "valley-pipe"]:
            raise ValueError("A valley comparison needs one bridge and one pressure conduit")
        crossing, conduit = process["streams"]
        inlet, bend, outlet = conduit["path"]
        if not (
            crossing["repeat"] and conduit["repeat"]
            and inlet[0] < bend[0] < outlet[0]
            and max(y for _, y in crossing["path"]) + .06 < inlet[1] < outlet[1] < bend[1]
        ):
            raise ValueError("A valley conduit must dip below the bridge and finish below its inlet")
    for action in ("bridgeTrace", "pressureTrace"):
        if action not in process:
            continue
        trace = process[action]
        if not (
            constructions == ["arches", "valley-pipe"] and isinstance(trace, dict)
            and type(trace.get("at")) in (int, float) and .12 <= trace["at"] <= .82
            and re.fullmatch(r"[a-z]+", trace.get("cue", ""))
        ):
            raise ValueError("A valley route trace needs a bridge, a conduit and a bounded cue")
    if setting == "water-route":
        route, *others = process["streams"]
        source, _, destination = route["path"]
        if (
            others or not route["repeat"]
            or abs(source[0] - destination[0]) < .3
            or not all(.15 <= x <= .85 and .25 <= y <= .65 for x, y in (source, destination))
        ):
            raise ValueError("A water route needs one continuous stream between well-separated endpoints")
    if "routeFill" in process and not (
        setting == "water-route"
        and isinstance(process["routeFill"], dict)
        and re.fullmatch(r"[a-z]+", process["routeFill"].get("cue", ""))
        and process["streams"][0]["timing"][1] <= .85
    ):
        raise ValueError("A route fill needs a water route and an arrival cue")
    if "boundary" in process and not 0 <= process["boundary"] <= 1:
        raise ValueError("Process boundary lies outside the shot")
    labels = process.get("labels", [])
    if len(labels) > 4 or any(
        not pair(item["position"]) or not 1 <= len(item["text"]) <= 48
        or ("target" in item and not pair(item["target"]))
        or ("cue" in item and not re.fullmatch(r"[a-z]+", item["cue"]))
        for item in labels
    ):
        raise ValueError("Invalid process label")


def direct_process(narration, label):
    """Plan only processes whose mechanism is explicit in the spoken beat."""
    line = narration.lower()
    if re.search(r"\b(?:not|never|cannot)\b|\b\w+n['’]t\b", line):
        return None

    def says(*patterns):
        return all(re.search(pattern, line) for pattern in patterns)

    def stream(path, *, count=32, spread=(.05, .06), radii=(2, 2), timing=(0, 1),
               color="#b8f3f7", repeat=False, **action):
        return dict(path=path, count=count, spread=list(spread), radii=list(radii),
                    timing=list(timing), color=color, repeat=repeat, **action)

    def scene(setting, *streams, **details):
        process = {"setting": setting, **details}
        if streams:
            process["streams"] = list(streams)
        validate_process(process)
        return {"background": "procedural", "process": process}

    # A direction is needed to animate an ice front rather than a generic cold lake.
    freezing = list(re.finditer(
        r"\b(freeze|freezes|freezing|froze|frozen) (?:first )?"
        r"(?:from (?:the )?(?:(?P<bed>bottom) up|(?P<top>top|surface) down)"
        r"|(?:at|on) (?:the )?(?P<surface>surface))\b", line,
    ))
    if freezing and says(r"\b(?:water|lakes?|ponds?)\b"):
        directions = {"bed" if match["bed"] else "surface" for match in freezing}
        is_question = re.match(r"[^.!?]*\?", line[freezing[0].end():])
        if not is_question or ("bed" in directions and line.startswith("what if ")):
            direction = "compare" if len(directions) > 1 else next(iter(directions))
            return scene("freezing-front", timing=[.08, .92], cue=freezing[0][1], direction=direction)

    transformation = re.search(
        r"\b(turns|turned|transforms|transformed) "
        r"(?:half of |some of |all of )?"
        r"(?:(?:his|her|their|the) |(?-i:[A-Z][\w-]+)['’]s )?"
        r"(?:men|sailors|crew|travelers|travellers) into (pigs|swine)\b",
        narration, re.I,
    )
    if transformation and not re.match(r"[^.!?]*\?", narration[transformation.end():]):
        cue, result = (word.lower() for word in transformation.groups())
        if len(re.findall(rf"\b{cue}\b", line)) == 1:
            result_cue = {"resultCue": result} if len(re.findall(rf"\b{result}\b", line)) == 1 else {}
            return scene("human-to-swine", timing=[.12, .90], cue=cue, **result_cue)

    name = r"(?-i:[A-Z][\w’'-]+)"
    person = rf"(?:the (?:returning )?(?:travell?er|visitor|owner|keeper|man|woman|sailor)|{name})"
    recognition = re.search(
        rf"\bdog(?:, {name},| {name})? (?:(?:still|finally) )?(recogni[sz](?:es|ed)) "
        rf"(?:{person}|(?:his|her|its) (?:owner|keeper)|(?:him|her)(?=\s*(?:[,.!?;:]|$)))\b"
        rf"|\b(?:he|she|{person}) (?:is|was) (recogni[sz]ed) (?:only )?by "
        rf"(?:his|her|the|a) (?:(?:faithful|old|loyal) )?dog\b",
        narration, re.I,
    )
    if recognition and not re.match(r"[^.!?]*\?", narration[recognition.end():]):
        cue = next(filter(None, recognition.groups())).lower()
        if len(re.findall(rf"\b{cue}\b", line)) == 1:
            return scene("dog-recognition", timing=[.08, .94], cue=cue, recognitionAt=.60)

    rest = re.search(
        r"\bthe (cyclops|giant|travell?er|guard|sailor) (drinks|drank) "
        r"(?:[a-z]+ ){0,5}[a-z]+(?:,\s+|\s+and\s+)(falls|falling|fell) asleep\b", line,
    )
    if rest and not re.match(r"[^.!?]*\?", line[rest.end():]):
        actor, cue, sleep_cue = rest.groups()
        if all(len(re.findall(rf"\b{word}\b", line)) == 1 for word in (cue, sleep_cue)):
            return scene("drink-and-sleep", timing=[.10, .94], cue=cue, sleepCue=sleep_cue,
                         sleepAt=.63, oneEye=actor == "cyclops")

    vessel = r"(?:ships?|boats?|fleets?|vessels?)"
    for clause in re.findall(r"[^.!?]+[.!?]?", line):
        if clause.endswith("?") or not re.search(rf"\b(?:{vessel}|sailors|crew)\b", clause):
            continue
        drift = re.search(
            r"\b(storms?) (?:drives?|drove|blows?|blew|push(?:es|ed)?) [^,;:]{1,72} off course\b"
            r"|\b(?:driven|blown|pushed) off course by (?:an? |the )?"
            r"(?:(?:fierce|powerful|violent|severe|heavy|strong) )?(storms?)\b",
            clause,
        )
        if drift and len(re.findall(r"\bcourse\b", line)) == 1:
            return scene("sea-voyage", timing=[.04, .94], cue="course",
                         stormCue=next(filter(None, drift.groups())), stormAt=.40, courseAt=.55)

    landfall = re.search(
        rf"\b(?:{vessel} (?:finally )?(?:reach(?:es|ed)?|arriv(?:e|es|ed) (?:at|off)) "
        rf"|(?:{vessel}|sailors?) (?:finally )?land(?:s|ed)? (?:at|on) )"
        r"(?:the |an? )?(shore|coast|harbou?r|island)\b", line,
    )
    if landfall and not re.match(r"[^.!?]*\?", line[landfall.end():]):
        cue = landfall[1]
        if len(re.findall(rf"\b{cue}\b", line)) == 1:
            return scene("sea-voyage", timing=[.04, .70], cue=cue, landfall=True)

    departure = re.search(
        rf"\b{vessel} (leave|leaves|left|depart from|departs from|departed from) "
        r"(?:the |an? )?(?:shore|coast|harbou?r|island)\b", line,
    )
    if departure and not re.match(r"[^.!?]*\?", line[departure.end():]):
        cue = departure[1].split()[0]
        if len(re.findall(rf"\b{cue}\b", line)) == 1:
            return scene("sea-voyage", timing=[.08, .94], cue=cue, departure=True, coastLayout="headlands")

    boarding = re.search(
        rf"\b(?:sailors|crew) (?:re[- ](embarks?|embarked)\b|(boards?|boarded) (?:the |an? ){vessel}\b)",
        line,
    )
    if boarding and not re.match(r"[^.!?]*\?", line[boarding.end():]):
        cue = next(filter(None, boarding.groups()))
        if len(re.findall(rf"\b{cue}\b", line)) == 1:
            return scene("sea-voyage", timing=[.07, .95], cue=cue, boarding=True)

    fleet_counts = ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
    fleet = re.match(
        rf"homebound from [a-z][a-z '\-]{{0,65}}, [^,.!?]{{1,75}} and (?:his|her|their) "
        rf"({'|'.join(fleet_counts)}|1[0-2]|[2-9]) ships\b",
        line,
    )
    if (fleet and not re.match(r"[^.!?]*\?", line[fleet.end():])
            and len(re.findall(r"\bhomebound\b", line)) == 1):
        count = fleet[1]
        size = int(count) if count.isdecimal() else fleet_counts.index(count) + 2
        return scene("sea-voyage", timing=[0, .96], cue="homebound", fleetSize=size)

    voyage = re.search(
        r"\b(sail|sails|sailed) (?:across|out into|over|through) (?:the |an? )?"
        r"(?:(?:open|rough|calm|stormy) )?(?:seas?|ocean|waters)\b"
        r"|\b(set|sets) sail (?:across|out into|over|through) (?:the |an? )?"
        r"(?:(?:open|rough|calm|stormy) )?(?:seas?|ocean|waters)\b", line,
    )
    if voyage and not re.match(r"[^.!?]*\?", line[voyage.end():]):
        cue = next(filter(None, voyage.groups()))
        if len(re.findall(rf"\b{cue}\b", line)) == 1:
            storm = re.search(r"\b(?:storm|storms|stormy)\b", line[voyage.start():])
            weather = {"stormCue": storm[0], "stormAt": .55} if storm else {}
            return scene("sea-voyage", timing=[.08, .94], cue=cue, **weather)

    hike = re.search(
        r"\b(walk(?:s|ed)?|hik(?:e|es|ed)|climb(?:s|ed)?|travel(?:s|led|ed)?) "
        r"(?:up|along|across|through) (?:the |an? )?(?:rocky |mountain |steep )?"
        r"(?:mountains?|trail|rocky path)\b", line,
    )
    if hike and not re.match(r"[^.!?]*\?", line[hike.end():]):
        cue = hike[1]
        if len(re.findall(rf"\b{cue}\b", line)) == 1:
            return scene("trail-traverse", timing=[.08, .94], cue=cue)

    eccentric_cam = re.fullmatch(
        r"(?:[^.!?]+\? )?"
        r"(?:as|when) (?:an?|the) (?:circular cam with an off[- ]center axle|eccentric cam) "
        r"(rotates|turns),? (?:it (?:raises and lowers|lifts and lowers) (?:a|the) "
        r"(?:flat-faced )?follower|(?:a|the) (?:flat-faced )?follower (?:rises and falls|moves up and down))"
        r"[.!?]?", line.strip(),
    )
    if eccentric_cam:
        rotation = eccentric_cam[1]
        if len(re.findall(rf"\b{rotation}\b", line)) == 1:
            return scene("eccentric-cam", timing=[.10, .90], cue=rotation)

    pendulums = re.fullmatch(
        r"(?:[^.!?]+\? )?"
        r"(?:(?:when (?:you |we )?(release) (?:both|the two) pendulums together|"
        r"when (?:both|the two) pendulums are (released) together), |"
        r"(release) both pendulums together and )"
        r"(?:the shorter pendulum swings faster(?: than the longer (?:pendulum|one))?|"
        r"the longer pendulum swings more slowly(?: than the shorter (?:pendulum|one))?)"
        r"[.!?]?", line.strip(),
    )
    if pendulums:
        release = next(filter(None, pendulums.groups()))
        if len(re.findall(r"\breleases?\b|\breleased\b", line)) == 1:
            return scene("pendulum-comparison", timing=[.10, .90], cue=release)

    rack_drive = re.search(
        r"\bpinion(?: gear)? (?:(?:can )?(drives?|moves?|push(?:es)?) (?:the |a )?rack "
        r"(?:in a straight line|linearly)|(makes) (?:the |a )?rack slide|"
        r"(turns|rotates), (?:driving|moving|pushing) (?:the |a )?rack "
        r"(?:in a straight line|linearly))\b", line,
    )
    if rack_drive and not re.search(
        r"\b(?:above|below|left|right|clockwise|anticlockwise|counterclockwise|"
        r"upwards?|downwards?|vertical(?:ly)?|curved|degrees?)\b|"
        r"\b(?:via|through) (?:\w+ ){0,3}(?:gear|pinion|belt|chain)\b|\d", line,
    ):
        return scene("rack-and-pinion", timing=[.10, .86], cue=next(filter(None, rack_drive.groups())))

    gears = re.search(
        r"\b(\d{2})[- ]tooth (?:spur )?gear (drives|driving) (?:a |the )?"
        r"(\d{2})[- ]tooth (?:spur )?gear\b", line,
    )
    relative_gears = re.search(
        r"\b(small(?:er)?|larger?) (?:spur )?gear (drives|driving|turns) "
        r"(?:a |the )?(small(?:er)?|larger?) (?:spur )?(?:gear|one)\b", line,
    )
    meshing_gears = re.search(
        r"\b(?:two (?:spur )?gears (mesh|engage)|(?:the |their )teeth (mesh|interlock))\b", line,
    )
    gear_geometry = re.search(
        r"\b(?:internal|ring|planetary|bevel|worm|rack|belt|chain|idler|"
        r"clockwise|anticlockwise|counterclockwise)\b", line,
    )
    tooth_ratio = re.search(
        r"\bgear ratio (?:compares|is the ratio of) (?:the )?(tooth) counts\b", line,
    )
    gear_tradeoff = re.search(
        r"\btrade(?:off|[- ]off)? between torque and (?:rotational )?speed "
        r"depends on which (?:of the two )?(?:gears|toothed wheels) (?:drives|is doing the driving)\b",
        line,
    )
    if not gear_geometry and not re.search(r"\d|\b(?:not|equal|same|identical)\b", line):
        if tooth_ratio:
            return scene("gear-pair", teeth=[16, 28], timing=[.10, .88], cue=tooth_ratio[1],
                         illustration="tooth-count")
        if gear_tradeoff:
            return scene("gear-pair", teeth=[16, 28], timing=[.10, .88], cue="torque",
                         illustration="tradeoff")
    if (
        (gears or relative_gears or meshing_gears)
        and len(re.findall(r"\bgears?\b", line)) <= 2
        and not gear_geometry
    ):
        if gears and len(re.findall(r"\bgears?\b", line)) == 2:
            teeth = [int(gears[1]), int(gears[3])]
            if all(12 <= count <= 36 for count in teeth):
                return scene("gear-pair", teeth=teeth, timing=[.10, .88], cue=gears[2])
        elif not gears and not re.search(
            r"\d|\b(?:twice|thrice|half|third|quarter|double|triple|equal)\b", line,
        ):
            if relative_gears:
                sizes = [16 if relative_gears[index].startswith("small") else 28 for index in (1, 3)]
                if sizes[0] != sizes[1]:
                    rising = r"(?:increas(?:es?|ing)|rais(?:es?|ing))"
                    falling = r"(?:decreas(?:es?|ing)|reduc(?:es?|ing))"
                    torque_trend, speed_trend = (rising, falling) if sizes[0] < sizes[1] else (falling, rising)
                    claim = line[relative_gears.end():]
                    if re.search(
                        rf"\b(?:{speed_trend} (?:the )?torque|torque {speed_trend}|"
                        rf"{torque_trend} (?:the )?(?:rotational )?speed|(?:rotational )?speed {torque_trend})\b",
                        claim,
                    ):
                        return None
                    torque = re.search(rf"\b(?:{torque_trend} (?:the )?torque|torque {torque_trend})\b", claim)
                    return scene("gear-pair", teeth=sizes, timing=[.10, .88],
                                 cue=relative_gears[2], illustration="relative-size",
                                 **({"torqueCue": "torque"} if torque else {}))
            elif re.search(r"\bgears?\b", line):
                return scene("gear-pair", teeth=[20, 20], timing=[.10, .88],
                             cue=next(filter(None, meshing_gears.groups())), illustration="meshing")

    # Only animate one lever with the fulcrum between the effort and the load.
    if len(re.findall(r"\blevers?\b", line)) == 1 and re.search(
        r"\b(?:(?:first[- ]class|equal[- ]arm) lever|fulcrum (?:is )?between "
        r"(?:the effort and (?:the )?load|the load and (?:the )?effort))\b", line
    ):
        push = re.search(
            r"\b(push(?:es|ed|ing)?|press(?:es|ed|ing)?)\s+down(?:wards?)?\s+"
            r"on\s+(?:the )?effort (?:arm|end)\s+(?:lifts?|raises?)\s+(?:the |a )?(?:load|weight)\b",
            line,
        )
        twice = re.search(r"\beffort arm (?:is )?twice as long as (?:the )?load arm\b", line)
        equal = re.search(r"\b(?:equal[- ]arm lever|equal[- ]length arms|arms of equal length)\b", line)
        if push and bool(twice) != bool(equal):
            ratio = 2 if twice else 1
            return scene(
                "lever", effortRatio=ratio, timing=[.10, .86], cue=push[1],
                labels=[{"text": "Equal arms" if ratio == 1 else "Effort arm is twice as long",
                         "position": [.5, .204]}],
            )

    pulley_comparison = re.fullmatch(
        r"(?:[^.!?]+\? )?(?:for|with) (?:the )?same rope (?:travel|movement), "
        r"(?:(?:the )?load (rises|moves up) (?:just )?as far with (?:a|one) (?:single )?fixed pulley "
        r"(?:and|but) half as far with (?:a|one) (?:single )?movable pulley"
        r"|a (?:single )?movable pulley (raises|lifts) the load half the distance,? "
        r"(?:while|and) a (?:single )?fixed pulley (?:raises|lifts) it the full distance)[.!]?",
        line,
    )
    if pulley_comparison:
        cue = (pulley_comparison[1] or pulley_comparison[2]).split()[0]
        return scene("pulley", mount="comparison", timing=[.10, .88], cue=cue)

    if re.fullmatch(
        r"(?:with|on) a (?:single )?movable pulley, two (?:lengths of rope|rope strands) share the (?:weight|load)\. "
        r"ideally, half the load['’]s weight in pulling force holds it steady\.",
        line,
    ):
        return scene("pulley", mount="movable", view="strand-forces", timing=[.08, .44],
                     cue="share", forceCue="half")

    if re.fullmatch(
        r"the two-wheel (?:pulley )?(?:setup|system) trades force for distance\. "
        r"you pull twice as far for the same lift, with the same work in the ideal case\.",
        line,
    ):
        return scene("pulley", mount="redirected-movable", view="work-tradeoff",
                     timing=[.12, .86], cue="pull")

    pulls = list(re.finditer(r"\b(pull(?:s|ed|ing)?)\s+(up|down)(?:ward(?:s)?)?\b", line))
    pull = pulls[0] if len(pulls) == 1 else None
    lifts_load = says(r"\b(?:lift(?:s|ed|ing)?|rais(?:e[sd]?|ing))\b", r"\b(?:load|weight)\b") or says(
        r"\b(?:load|weight) (?:rises|moves up)\b"
    )
    wheels = len(re.findall(r"\bpulleys?\b", line))
    pulley_pair = re.search(r"\b(?:one|a) (fixed|movable) pulley and (?:one|a) (fixed|movable) pulley\b", line)
    pulley_positions = re.search(
        r"\b(?:the )?upper (pulley|wheel) (?:is|stays) fixed,? (?:and|while) "
        r"(?:the )?lower movable pulley (?:carries|supports|lifts|raises) (?:the )?(?:load|weight)\b",
        line,
    )
    free_end_pull = re.search(r"\bfree end(?: of the rope)? is pulled down(?:wards?)?\b", line)
    if (
        pull and pull[2] == "down"
        and not re.search(r"\b(?:three|four|five|more|additional|another|not)\b|\d", line)
        and (
            lifts_load and wheels == 2 and pulley_pair and pulley_pair[1] != pulley_pair[2]
            or pulley_positions and free_end_pull and wheels == (2 if pulley_positions[1] == "pulley" else 1)
        )
    ):
        return scene("pulley", mount="redirected-movable", timing=[.10, .88], cue=pull[1])

    # An open end rising directly from a movable pulley must be pulled upward.
    pulley = re.search(r"\b(?:single )?(fixed|movable) pulley\b", line)
    if (
        pulley and pull and lifts_load and wheels == 1
        and not says(r"\b(?:compound|redirect|redirects|second wheel|two wheels)\b")
        and (pulley[1], pull[2]) in {("fixed", "down"), ("movable", "up")}
    ):
        mount = pulley[1]
        return scene(
            "pulley", mount=mount, timing=[.10, .88], cue=pull[1],
            labels=[{"text": f"{mount.title()} pulley", "position": [.5, .204]}],
        )

    # Match the mechanism within a single clause to avoid borrowing unrelated
    # objects or actions from another part of the spoken beat.
    droplet_scatter = re.search(
        r"\b(?:water )?droplets?\s+(?:in (?:clouds?|fog|mist)\s+)?"
        r"(?:(?:can|also)\s+)*(scatter(?:s|ing)?)\s+(?:sun)?light\b", line
    )
    mirror_reflection = re.search(
        r"\b(?:flat|plane) mirrors?\s+(?:(?:can|also)\s+)*"
        r"(reflect(?:s|ing)?)\s+(?:a beam of )?light\b", line
    )
    media_crossing = r"(air\s+(?:into|to)\s+water|water\s+(?:into|to)\s+air)"
    ray_subject = r"light(?:\s+rays?)?"
    ray_bend = r"(bend(?:s)?|refract(?:s)?)"
    ray_travel = r"(?:pass(?:es|ing)?|travel(?:s|ing)?|cross(?:es|ing)?|go(?:es|ing)?)"
    water_refraction = re.search(
        rf"\b{ray_subject}\s+(?:(?:can|also)\s+)*{ray_bend}\s+"
        rf"(?:as|when)\s+(?:(?:it|they)\s+)?{ray_travel}\s+from\s+{media_crossing}\b",
        line,
    )
    bend, media = water_refraction.groups() if water_refraction else (None, None)
    if not bend and (crossing := re.search(
        rf"\b(?:as|when)\s+{ray_subject}\s+{ray_travel}\s+from\s+{media_crossing},\s+"
        rf"(?:it|they)\s+{ray_bend}\b",
        line,
    )):
        media, bend = crossing.groups()
    specified_angle = re.search(r"°|\bdegrees?\b", line)
    if bend and (
        specified_angle
        or re.search(r"\b(?:never|cannot|not|straight through|without bending)\b", line)
    ):
        bend = None
    total_reflection = re.search(
        r"\blight\s+(?:(?:can|also)\s+)*(?:undergo(?:es)?|experienc(?:e|es))\s+"
        r"(total)\s+internal\s+reflection\s+at\s+(?:a|the)\s+water[-– ]air\s+"
        r"(?:interface|boundary|surface)\b",
        line,
    )
    glass_refraction = re.search(
        r"\blight\s+(?:can\s+)?(bend(?:s)?|refract(?:s)?)\s+"
        r"(?:as|when)\s+(?:it\s+)?(?:passes?|travels?)\s+through\s+"
        r"(?:a\s+)?parallel-sided\s+glass\s+(?:slab|block)\b",
        line,
    )
    fiber_reflection = re.search(
        r"\blight(?: rays?)?\s+(?:can\s+)?(?:travels?|moves?|passes?|propagates?)\s+"
        r"(?:along|down|through)\s+(?:an?\s+|the\s+)?(?:optical )?fib(?:er|re)\s+"
        r"(?:by|through|via)\s+(total)\s+internal reflection\b",
        line,
    )
    if fiber_reflection and not re.search(r"\b(?:scattered|leaks?|escapes|never|not|cannot)\b|\d", line):
        axis, half_height, slope = .49, .013, .10
        upper, lower = axis - half_height, axis + half_height
        return scene(
            "optics", target={"material": "optical-fiber", "position": [.5, axis]},
            rays=[[[.09, upper + .14 * slope], [.23, upper], [.49, lower], [.75, upper],
                   [.91, upper + .16 * slope]]],
            timing=[.10, .89], cue=fiber_reflection[1],
        )
    lens_focus = re.search(
        r"\b(?:convex|converging) lens\s+(?:can\s+)?"
        r"(?:(focus(?:es)?)\s+parallel (?:light rays|rays(?: of light)?)\b|"
        r"(bring(?:s)?)\s+parallel (?:light rays|rays(?: of light)?)\s+to\s+(?:a|one) focus\b)",
        line,
    )
    if lens_focus and not re.search(
        r"\b(?:diverg(?:e|es|ing|ent)|concave|lenses|second lens|another lens|virtual|"
        r"focal lengths?|underwater|immersed)\b|\d", line
    ):
        lens_x, axis = .48, .51
        return scene(
            "optics", target={"material": "converging-lens", "position": [lens_x, axis]},
            rays=[[[.09, y], [lens_x, y], [.82, axis]] for y in (.435, axis, .585)],
            timing=[.05, .91], cue=lens_focus[1] or lens_focus[2],
            labels=[
                {"position": [.24, .385], "text": "Parallel rays"},
                {"position": [lens_x, .658], "text": "Converging lens"},
            ],
            **({"focusCue": "focus"} if lens_focus[2] else {}),
        )
    lens_spread = re.search(
        r"\b(?:concave|diverging) lens\s+(?:can\s+)?"
        r"(?:(diverges?)\s+parallel (?:light rays|rays(?: of light)?)\b|"
        r"(spreads?)\s+parallel (?:light rays|rays(?: of light)?)\s+(?:apart|out)\b|"
        r"(makes?)\s+parallel (?:light rays|rays(?: of light)?)\s+diverge\b)",
        line,
    )
    if lens_spread and not re.search(
        r"\b(?:convex|converging|lenses|second lens|another lens|focal lengths?|"
        r"underwater|immersed|never|not|cannot)\b|\d", line,
    ):
        lens_x, axis, focus_x, end_x = .48, .51, .22, .9
        rays = [
            [[.09, y], [lens_x, y], [end_x, axis + (y - axis) * (end_x - focus_x) / (lens_x - focus_x)]]
            for y in (.445, axis, .575)
        ]
        return scene(
            "optics",
            target={"material": "diverging-lens", "position": [lens_x, axis], "virtualFocusX": focus_x},
            rays=rays, timing=[.05, .91], cue=next(cue for cue in lens_spread.groups() if cue),
            labels=[
                {"position": [.24, .385], "text": "Parallel rays"},
                {"position": [lens_x, .658], "text": "Diverging lens"},
            ],
        )
    if droplet_scatter:
        target = {"material": "droplets", "position": [.57, .48]}
        if says(r"\b(?:clouds?|fog|mist)\b"):
            target["revealRadius"] = .225
        wide_view = {}
        vapor = re.search(
            r"\b(vapor|vapour)\s+(?:itself\s+)?(?:is|remains)\s+(?:still\s+)?invisible\b",
            line[droplet_scatter.end():],
        )
        if vapor and says(r"\bclouds?\b"):
            wide_view = {"wideView": {"light": [.18, .37], "cloud": [.70, .238],
                                      "at": .68, "cue": vapor[1]}}
        return scene(
            "optics", target=target,
            rays=[
                [[.08, .443], [.51, .443], [.42, .35]],
                [[.08, .458], [.59, .458], [.86, .36]],
                [[.08, .475], [.49, .475], [.77, .42]],
                [[.08, .492], [.63, .492], [.92, .515]],
                [[.08, .51], [.55, .51], [.81, .59]],
                [[.08, .528], [.61, .528], [.55, .64]],
            ],
            timing=[.05, .91], cue=droplet_scatter[1],
            labels=[
                {"position": [.23, .403], "text": "Incoming light"},
                {"position": [.63, .675], "text": "Droplets scatter light", "cue": droplet_scatter[1]},
            ],
            **wide_view,
        )
    if mirror_reflection:
        return scene(
            "optics", target={"material": "mirror", "position": [.51, .56]},
            rays=[[[x - .25, .375], [x, .56], [x + .25, .375]]
                  for x in (.44, .51, .58)],
            timing=[.05, .9], cue=mirror_reflection[1],
            labels=[
                {"position": [.51, .61], "text": "Plane mirror"},
                {"position": [.77, .323], "text": "Reflected light", "cue": mirror_reflection[1]},
            ],
        )
    if glass_refraction and not re.search(
        r"\b(?:prism|lens|oblique faces?)\b|\b\d+(?:[.,]\d+)?\s*(?:°|degrees?\b)", line
    ):
        origin, entry, lower_face, exit_y = [.10, .335], [.36, .445], .566, .687
        slope = (entry[0] - origin[0]) / (entry[1] - origin[1])
        incidence = atan(PORTRAIT_ASPECT * slope)
        internal = asin(sin(incidence) / GLASS_REFRACTIVE_INDEX)
        exit_x = entry[0] + tan(internal) * (lower_face - entry[1]) / PORTRAIT_ASPECT
        return scene(
            "optics", target={"material": "glass-slab", "position": entry},
            rays=[[origin, entry, [exit_x, lower_face], [exit_x + slope * (exit_y - lower_face), exit_y]]],
            timing=[.05, .91], cue=glass_refraction[1],
            labels=[
                {"position": [.13, .408], "text": "Air"},
                {"position": [.16, .508], "text": "Glass"},
                {"position": [.13, .609], "text": "Air"},
            ],
        )
    if total_reflection or (bend and media.startswith("water")):
        if specified_angle:
            return None
        impact = [.48, .49]
        incidence = radians(60 if total_reflection else 30)
        source_depth = .12 if total_reflection else .15
        horizontal_run = tan(incidence) * source_depth / PORTRAIT_ASPECT
        origin = [impact[0] - horizontal_run, impact[1] + source_depth]
        if total_reflection:
            exit_point = [impact[0] + horizontal_run, origin[1]]
            action, result, position = "total-reflection", "Total internal reflection", [.56, .675]
            cue = total_reflection[1]
        else:
            exit_y = .34
            outgoing = asin(WATER_REFRACTIVE_INDEX * sin(incidence))
            exit_point = [impact[0] + tan(outgoing) * (impact[1] - exit_y) / PORTRAIT_ASPECT, exit_y]
            action, result, position = "emergence", "Refracted light", [.75, .298]
            cue = bend
        return scene(
            "optics", target={"material": "water-surface", "position": impact},
            interfaceAction=action, rays=[[origin, impact, exit_point]],
            timing=[.05, .91], cue=cue,
            labels=[
                {"position": [.13, .44], "text": "Air"},
                {"position": [.13, .55], "text": "Water"},
                {"position": position, "text": result, "cue": cue},
            ],
        )
    if bend:
        origin, impact, exit_y = [.17, .31], [.48, .49], .672
        # Convert from normalized coordinates before applying Snell's law.
        incoming = atan(PORTRAIT_ASPECT * (impact[0] - origin[0]) / (impact[1] - origin[1]))
        refracted = asin(sin(incoming) / WATER_REFRACTIVE_INDEX)
        exit_x = impact[0] + tan(refracted) * (exit_y - impact[1]) / PORTRAIT_ASPECT
        return scene(
            "optics", target={"material": "water-surface", "position": impact},
            rays=[[origin, impact, [exit_x, exit_y]]],
            timing=[.05, .91], cue=bend,
            labels=[
                {"position": [.13, .44], "text": "Air"},
                {"position": [.13, .55], "text": "Water"},
                {"position": [.77, .58], "text": "Refracted light",
                 "cue": bend},
            ],
        )

    # Each stream uses normalized position, a quadratic path and staggered particles.
    # The same stream can collect on a surface, drift upward or follow a channel.
    water_channel = re.search(r"\b(?:aqueducts?|water|channels?|canals?|conduits?)\b", f"{label} {line}", re.I)
    if (water_channel and says(r"\b(?:valleys?|lowlands?)\b", r"\bhigh.pressure\b")
            and (bridge_word := re.search(r"\bbridges?\b", line))):
        bridge = [[.11, .37], [.5, .38], [.89, .39]]
        closed_pipe = [[.12, .484], [.50, .797], [.88, .515]]
        bridge_cue = bridge_word.group()
        return scene("channel",
                     stream(bridge, count=15, timing=(0, .65), repeat=True, construction="arches"),
                     stream(closed_pipe, count=16, timing=(0, .6), repeat=True, construction="valley-pipe"),
                     bridgeTrace={"at": .45, "cue": bridge_cue},
                     pressureTrace={"at": .68, "cue": "pressure"},
                     labels=[
                         {"position": [.5, .311], "text": "Bridge channel", "target": [.5, .372],
                          "cue": bridge_cue},
                         {"position": [.5, .707], "text": "Closed pressure conduit",
                          "target": [.5, .666], "cue": "pressure"},
                     ])
    if water_channel and says(r"\b(?:steeper|steepness)\b", r"\b(?:gradient|slope)\b", r"\bflow\b"):
        shallow = [[.13, .42], [.5, .433], [.87, .446]]
        steep = [[.13, .55], [.5, .59], [.87, .63]]
        return scene("channel",
                     stream(shallow, count=14, timing=(0, .55), repeat=True),
                     stream(steep, count=14, timing=(0, .29), repeat=True),
                     flowRelease={"at": .25, "cue": "faster"},
                     labels=[{"position": [.31, .38], "text": "Gentler slope"},
                             {"position": [.31, .51], "text": "Steeper slope"}])
    if (
        re.search(r"\b(?:aqueducts?|irrigation|water)\b", f"{label} {line}", re.I)
        and says(r"\b(?:conduits?|pipes?|channels?)\b", r"\b(?:buried|underground)\b")
    ):
        return scene(
            "channel",
            stream([[.07, .55], [.57, .555], [.93, .59]], count=16, repeat=True,
                   timing=(0, .61), construction="buried"),
            cutaway={"timing": [.055, .59], "cue": "buried"},
            labels=[
                {"position": [.25, .321], "text": "Ground level", "target": [.25, .397]},
                {"position": [.65, .68], "text": "Buried water conduit", "target": [.68, .568],
                 "at": .62},
            ],
        )
    if says(r"\b(?:gradient|downhill)\b", r"\b(?:gravity|flows?)\b", r"\bwater\b"):
        grade_cue = re.search(r"\b(?:downward(?=\s+gradient)|downhill)\b", line)
        if not grade_cue:
            descent = [[.09, .46], [.5, .49], [.91, .52]]
            return scene("channel", stream(descent, count=15, timing=(0, .64), repeat=True),
                         labels=[{"position": [.5, .39], "text": "Downhill channel", "cue": "gravity"}])
        descent = [[.12, .46], [.50, .49], [.88, .52]]
        return scene("channel", stream(descent, count=15, timing=(0, .64), repeat=True,
                                       construction="stone-lined"),
                     terrainLight=[.73, .295], grade={"at": .56, "cue": grade_cue[0]})
    if (
        re.search(r"\b(?:aqueducts?|irrigation|water)\b", f"{label} {line}", re.I)
        and says(
            r"\b(?:conduits?|channels?)\b",
            r"\bmade of stone\b",
            r"\bfollow(?:s|ed|ing)? (?:the )?terrain\b",
        )
    ):
        return scene(
            "channel",
            stream([[0, .389], [.46, .46], [1, .567]], count=26, repeat=True,
                   timing=(0, .55), construction="open-masonry"),
            terrainLight=[1, .27],
            labels=[
                {"position": [.64, .69], "text": "Stone lining", "target": [.66, .548],
                 "cue": "stone"},
            ],
        )
    delivery = re.search(
        r"\b(?:moves?|moving|carr(?:y|ies|ying)|deliver(?:s|ing)?|transport(?:s|ing)?|brings?)"
        r"\s+water\s+from\s+[^,.;!?]{0,40}\b(?:sources?|reservoirs?|springs?|rivers?)"
        r"\s+(?:to|into)\s+(?:(?:a|the|nearby)\s+)*(cit(?:y|ies)|towns?|villages?)\b",
        line,
    )
    if delivery:
        return scene(
            "water-route",
            stream([[.23, .385], [.57, .405], [.77, .6]], count=17, repeat=True,
                   timing=(0, .68), color="#d6f7ff", cue="water"),
            routeFill={"cue": delivery[1]},
            labels=[
                {"position": [.23, .304], "text": "Water source"},
                {"position": [.77, .69], "text": "Settlement"},
            ],
        )
    if says(r"\baqueducts?\b", r"\bgravity\b", r"\bwater\b",
            r"\b(?:suppl(?:y|ies|ied|ying)|carr(?:y|ies|ied|ying))\b"):
        return scene(
            "channel",
            stream([[.06, .438], [.48, .457], [.94, .476]], count=18, repeat=True,
                   timing=(0, .37), construction="arches"),
            terrainLight=[.74, .299],
            labels=[
                {"position": [.58, .389], "text": "Water channel", "target": [.58, .46],
                 "cue": "water"},
            ],
        )
    parcel = re.search(
        r"\bair(?: parcel)?\s+(rises?|rising),?\s+(?:(?:it|and)\s+)?(expands?|expanding)\b",
        line,
    )
    cooling = re.search(r"\bcool(?:s|ing)?\b", line)
    if parcel and cooling and says(r"\b(?:lower pressure|pressure (?:falls|drops|decreases))\b"):
        return scene(
            "terrain",
            stream([[.4, .61], [.43, .51], [.57, .39]], count=23, radii=(32, 88),
                   timing=(.035, .92), color="#ffcf8c", colorEnd="#8de2fa",
                   form="parcel", cue=parcel[1], transformAt=.25, transformCue=parcel[2],
                   cooling={"at": .48, "cue": cooling[0]}, pressureArrows=True),
            terrainLight=[.18, .37],
            labels=[
                {"position": [.55, .254], "text": "Lower pressure aloft"},
                {"position": [.68, .583], "text": "Air expands", "cue": parcel[2]},
                {"position": [.69, .634], "text": "Air cools", "cue": cooling[0]},
            ],
        )
    if says(r"\bair\b", r"\b(?:rises|rising)\b", r"\b(?:vapor|vapour)\b") and not says(r"\bcondens\w*\b"):
        lift = re.search(r"\b(?:rises|rising)\b", line)[0]
        route = [[.32, .628], [.35, .47], [.63, .35]]
        streams = [stream(route, count=15, spread=(.31, .37), radii=(1.7, 3.5),
                          timing=(.04, .99), color="#addce9", form="airflow", cue=lift)]
        labels = [{"position": [.39, .33], "text": "Rising air", "cue": lift}]
        carries_nuclei = re.search(
            r"\b(carr(?:ies|ying))\s+(?:(?:tiny|small|airborne)\s+)*(?:particles?|dust|sea salt)\b",
            line,
        )
        if carries_nuclei:
            carry = carries_nuclei[1]
            streams.append(stream(route, count=12, spread=(.14, .2), radii=(3.4, 4.8),
                                  timing=(.16, 1), color="#ffcc85", cue=carry))
            labels.append({"position": [.70, .575], "text": "Airborne particles", "cue": carry})
        scenery = {"cloudBank": [.70, .238]} if says(r"\bclouds?\b[^?.!]*\?") else {}
        return scene("terrain", *streams, terrainLight=[.18, .37], labels=labels, **scenery)
    if says(r"\bcondens\w*\b", r"\bevaporat\w*\b", r"\bdroplets?\b", r"\bdri(?:er|yer) air\b"):
        condensation = re.search(r"\bcondens[a-z]*\b", line)[0]
        drying = re.search(r"\bdri(?:er|yer)(?= air\b)", line)[0]
        return scene(
            "droplet-comparison",
            *(stream([[x, y]] * 3, count=1, form="droplet", radii=(1, size),
                     timing=(.02, end), color="#a8e6f5", cue=condensation)
              for x, y, size, end in ((.19, .455, 47, .68), (.34, .534, 36, .77))),
            *(stream([[x, y]] * 3, count=1, form="droplet", radii=(size, 1),
                     timing=(.26, end), color="#b9e5ee", cue=drying)
              for x, y, size, end in ((.66, .455, 47, .93), (.81, .534, 36, .98))),
            labels=[
                {"position": [.25, .365], "text": "Droplets form"},
                {"position": [.75, .365], "text": "Droplets evaporate", "cue": drying},
            ],
        )
    puddle_evaporation = re.search(
        r"\bwater\s+(?:(?:can|slowly)\s+)*(evaporat(?:e|es|ing))\s+"
        r"from\s+(?:(?:the\s+)?surface\s+of\s+)?(?:a|the)\s+puddle\b",
        line,
    )
    if puddle_evaporation:
        return scene("liquid-level",
                     level={"range": [.454, .566], "timing": [.08, .92],
                            "cue": puddle_evaporation[1]},
                     labels=[{"position": [.50, .327], "text": "Time-lapse cross-section"}])
    condensation = re.search(r"\bcondens[a-z]*\b", line)
    if condensation and not says(r"\bevaporat\w*\b"):
        if says(r"\b(?:airborne particles|dust|salt|aerosols?|nuclei)\b"):
            cue = condensation[0]
            return scene("macro",
                         *(stream([[x, y]] * 3, count=1, form="droplet", radii=(1, 43),
                                  color="#a8e6f5", timing=(.06, end), cue=cue)
                           for x, y, end in ((.25, .39, .84), (.49, .48, .94), (.75, .38, .88))),
                         nuclei=True,
                         labels=[{"position": [.24, .285], "text": "Nucleus", "target": [.25, .39]},
                                 {"position": [.76, .285], "text": "Growing droplet",
                                  "target": [.76, .353], "cue": "droplets"}])
        growth = re.search(
            r"\bdroplets?\s+(?:(?:can|will)\s+)?"
            r"(?:(grow(?:s|ing)?)|(?:gets?|becomes?)\s+(larger))\b", line,
        )
        if growth and says(r"\b(?:water|vapor|vapour)\b"):
            return scene(
                "macro",
                *(stream([[x, y], [x, y], [x, y]], count=1, form="droplet",
                         radii=(43, radius), timing=(.07, end), color="#a8e6f5",
                         cue=growth[1] or growth[2])
                  for x, y, radius, end in ((.25, .39, 58, .89), (.49, .48, 70, .94), (.75, .38, 61, .98))),
            )
        if says(r"\bdew point\b"):
            cue = condensation[0]
            return scene(
                "cooling",
                *(stream([[x, y]] * 3, count=1, form="droplet", radii=(1, size),
                         timing=(.57, end), color="#a8e6f5", cue=cue)
                  for x, y, size, end in ((.58, .445, 37, .92), (.74, .532, 46, .96), (.85, .439, 29, .99))),
                cooling={"at": .36, "cue": "dew"},
                labels=[
                    {"position": [.42, .564], "text": "Dew point", "cue": "dew"},
                    {"position": [.73, .625], "text": "Water droplets", "cue": cue},
                ],
            )
    return None


def directed_material_motion(narration):
    """Render a narrated medium traveling along an explicit trajectory."""
    pattern = re.compile(
        r"\b(?P<subject>water|air|wind|currents?|sediment|particles?)\s+"
        r"(?:(?:can|could|would|will|may|then)\s+)?"
        r"(?P<cue>flows?|moves?|drifts?|rises?|sinks?|falls?|travels?)\b"
        r"(?P<rest>[^,.;!?]{0,52})(?P<stop>[,.;!?]|$)", re.I
    )
    for match in pattern.finditer(narration):
        # Do not turn an opening question or a negated clause into a demonstrated result.
        clause_start = max(narration.rfind(mark, 0, match.start()) for mark in ".!?") + 1
        remaining = re.split(r"(?<=[.!?])", narration[clause_start:], maxsplit=1)[0]
        if remaining.endswith("?") or re.search(r"\b(?:no|not|never|without)\b", remaining, re.I):
            continue
        subject, cue = (match[key].lower() for key in ("subject", "cue"))
        row = match["rest"].strip().casefold()
        if cue.startswith("rise") or re.match(r"up(?:ward|wards)\b", row):
            path = [[.36,.63],[.47,.47],[.59,.30]]
        elif cue.startswith(("sink", "fall")) or re.match(r"down(?:ward|wards)?\b", row):
            path = [[.36,.30],[.47,.46],[.59,.63]]
        elif re.match(r"(?:sideways|across|toward|towards)\b", row):
            path = [[.18,.50],[.49,.46],[.82,.48]]
        else:
            continue
        process = {
            "setting": "sky" if subject in {"air", "wind"} else "macro",
            "streams": [{"path": path, "count": 28, "spread": [.045,.045],
                         "radii": [3,3], "timing": [.1,.94], "repeat": False,
                         "color": "#a8e6f5", "cue": cue}],
            "labels": [{"position": [.5,.28], "text": subject.capitalize()}],
        }
        validate_process(process)
        return {"process": process, "background": "procedural"}



def visual_layers(scene, topic):
    narration=scene["narration"].lower()
    if direction := direct_process(scene["narration"], scene["label"]):
        return direction
    if re.search(r"\bclouds?\b",topic,re.I):
        if all(re.search(pattern,narration) for pattern in (
            r"\bdroplets?\b",r"\bcondens\w*\b",r"\bdri(?:er|yer) air\b",r"\bevaporat\w*\b"
        )):
            return {"effect":"cloud-droplet-balance","background":"procedural"}
    if direction := directed_material_motion(scene["narration"]):
        return direction
    if "animation" in scene:
        from motion_bridge import compile_spec
        if direction := compile_spec(scene):
            return direction
    mode=scene["motion"]
    accent={"flow":"#77dbea","route":"#e8b980","structure":"#e8b980","timeline":"#d7c2a0","compare":"#a7dce2"}.get(mode,"#f8c18a")
    layer={"type":"feature","kind":mode,"text":scene["label"],"color":accent}
    subject=(scene["label"]+" "+scene["narration"]).lower()
    if mode=="structure" and re.search(r"\b(arch|arches|bridge|viaduct)\b",subject):
        layer["variant"]="arch"
    elif mode in {"flow","structure"} and re.search(r"\b(channel|conduit|pipe|gradient|ditch|trough)\b",subject):
        layer["variant"]="channel"
    return {"layers":[layer],"blendMs":170}

def direct_sequence(scenes, topic, decisions):
    """Choose scene motion and preserve clear cuts between story stages."""
    story_stages = {
        "shore-arrival", "shore-departure", "fleet-crossing", "boarding",
        "human-to-swine", "dog-recognition", "drink-and-sleep",
    }
    directions = []
    previous = None
    previous_mechanism = None
    for scene, edit in zip(scenes, decisions, strict=True):
        direction = visual_layers(scene, topic)
        process = direction.get("process", {})
        stage = process.get("setting")
        if process.get("landfall"):
            stage = "shore-arrival"
        elif process.get("departure"):
            stage = "shore-departure"
        elif process.get("fleetSize"):
            stage = "fleet-crossing"
        elif process.get("boarding"):
            stage = "boarding"
        changes_stage = stage != previous and (stage in story_stages or previous in story_stages)
        mechanism = None
        if stage == "gear-pair":
            mechanism = (process.get("illustration"), process.get("teeth"))
        elif stage == "optics":
            mechanism = (process["target"]["material"], process.get("interfaceAction"))
        elif stage == "pulley":
            mechanism = (process["mount"], process.get("view"))
            if not directions and process.get("labels"):
                # Keep the single-wheel label clear of the opening title.
                process["labels"][0]["position"] = [.80, .302]
        changes_mechanism = stage == previous and mechanism != previous_mechanism
        direction["blendMs"] = 0 if directions and (changes_stage or changes_mechanism) else edit["blendMs"]
        directions.append(direction)
        previous = stage
        previous_mechanism = mechanism
    return directions


def motion_coverage(directions):
    """Describe what the renderer will animate, independently of planner mode names."""
    animated = {}
    stills = []
    for shot_id, direction in directions.items():
        if process := direction.get("process"):
            animated[shot_id] = process["setting"]
        elif direction.get("effect") == "cloud-droplet-balance":
            animated[shot_id] = direction["effect"]
        else:
            stills.append(shot_id)
    minimum = len(directions) // 2 + 1
    return {"animated": animated, "stills": stills, "minimum": minimum}


class SubjectMotionError(ValueError):
    pass


def require_subject_motion(coverage):
    count = len(coverage["animated"])
    minimum = coverage["minimum"]
    if count < minimum:
        stills = ", ".join(coverage["stills"])
        raise SubjectMotionError(f"Subject motion planned for {count} of "
                                 f"{count + len(coverage['stills'])} shots. "
                                 f"Need at least {minimum}. Still-based shots: {stills}.")
