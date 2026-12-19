"""Prepare a local seven-beat plan for the existing production worker."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "factory"), str(ROOT / "animation")]

import compact_scene
from educational_acceptance import server
from intelligence import ENTERTAINMENT_VERSION, object_schema, qwen_json, validate_technical_plan, write
import capstan_rig
import compass_rig
import dune_rig
import ginkgo_rig
import glacier_bend_rig
import ice_crystal_rig
import iris_rig
import lobster_molt_rig
import piano_damper_rig
from scene_director import compile_book
from scene_raster import visual_check

MANIFEST = ROOT / ".scratch/combined-production-batch-v1.json"
MODEL = ROOT / "factory/models/Qwen3.5-4B-Q4_K_M.gguf"
PIANO_FACTS = {
    "hook": "A piano note can stop when the player releases the key, because a felt damper meets the vibrating string.",
    "lift": "On the grand-piano action shown, pressing a key lifts its damper clear. Say 'lifts'.",
    "strike": "The hammer strikes the string from below and rebounds, leaving the wire free. Say 'strikes'.",
    "ring": "The stretched string vibrates while its ends stay fixed. The drawing slows and exaggerates the movement.",
    "damp": "Releasing the key lets the felt return; contact absorbs vibration and shortens the sound. Say 'returns'.",
    "sustain": "With the sustain pedal held, dampers stay lifted even when keys are released. The note can fade naturally.",
    "compare": "In the top example the felt drops, in the bottom example the pedal holds it clear. Compare the result.",
}
CAPSTAN_FACTS = {
    "hook": "An anchor is too heavy for sailors to lift by hand, so they haul its cable with a capstan.",
    "crew": "Sailors push removable bars while walking in a circle. Their pushes turn a vertical drum together.",
    "leverage": "A long bar gives more turning effect for the same push than a short bar.",
    "grip": "Turns of the smaller messenger rope grip the drum by friction and move as the capstan turns.",
    "messenger": "On a large sailing warship, temporary lashings called nippers join the moving messenger to the heavy anchor cable.",
    "lift": "The anchor cable comes through the opening in the hull. As the crew hauls it in, the anchor rises.",
    "payoff": "The bar ends travel farther than the rope does. The advantage is a stronger pull over a shorter distance.",
}
ICE_FACTS = {
    "hook": "A branching snow crystal has six main directions. The reason starts inside the ice, not in the shape of a cloud.",
    "lattice": "In ordinary ice, water molecules form a repeating three-dimensional lattice. Looking down its main axis reveals the hexagonal pattern shown schematically.",
    "seed": "A small ice crystal grows as water vapor from the cold air deposits directly on it.",
    "faces": "A thin hexagonal plate can show six flat sides without having any long arms.",
    "tips": "In conditions that favor branching, the six corners grow out faster and become six main arms.",
    "branches": "Small branches can grow from those arms. The detailed shape varies with temperature and moisture as the crystal grows.",
    "compare": "Both a simple plate and a branching snow crystal reflect the same sixfold symmetry, even when their outlines look very different.",
}
GINKGO_FACTS = {
    "hook": "The autumn gold of a ginkgo leaf is partly a color it already had during summer.",
    "green": "In summer chlorophyll is abundant. It absorbs light for photosynthesis and makes the leaf look green.",
    "season": "In autumn, shorter days and changing temperatures help trigger seasonal shutdown in the leaf.",
    "breakdown": "During senescence, chlorophyll breaks down. The healthy summer leaf also contained yellow pigments.",
    "yellow": "As the green fades, yellow carotenoid pigments become visible and give the ginkgo leaf its gold color.",
    "drop": "Later a separation layer forms where the stalk meets the twig, and the leaf can fall.",
    "payoff": "Compare a green summer ginkgo leaf and a gold autumn one: changing pigment balance reveals yellow.",
}
IRIS_FACTS = {
    "hook": "A pupil can get smaller when a light comes on. The colored ring around it controls the opening.",
    "anatomy": "The iris is the colored tissue. The pupil is the dark opening in its center, where light enters.",
    "bright": "With bright light, the pupil becomes smaller and reduces the amount of light entering the eye.",
    "ring": "A circular muscle at the inner edge of the iris contracts and makes the pupil narrower.",
    "dim": "In dim light, the pupil becomes larger so more of the available light can enter.",
    "radial": "The circular muscle relaxes and radially arranged dilator fibers pull the inner iris outward, so the pupil opens wider.",
    "compare": "Compare the smaller opening in bright light and the larger opening in dim light; the iris adjusts both automatically.",
}
DUNE_FACTS = {
    "hook": "A dune can move without the entire pile sliding at once. Wind transports grains across its surface.",
    "hop": "Wind rolls and lifts sand grains. Many bounce in short hops, and their impacts can dislodge more grains.",
    "windward": "Wind pushes the hopping grains up the gentle slope that faces into the wind.",
    "crest": "When grains cross the crest they can settle on the sheltered side, just beyond the top.",
    "slip": "Accumulated sand can become unstable on the steep downwind face and slide down in a small avalanche.",
    "migration": "Sand removed from the upwind side collects on the downwind side, shifting the dune's profile in the direction of the wind.",
    "payoff": "A fixed rock makes the shift visible. Individual grains move, so the whole dune changes position over time.",
}
COMPASS_FACTS = {
    "hook": "A needle that can tilt follows Earth's field downward near the northern magnetic dip pole.",
    "field": "A freely rotating dip needle can align with the local magnetic field. Its angle below or above horizontal is inclination.",
    "equator": "Near the magnetic equator, the field is nearly horizontal, so the dip needle settles nearly level.",
    "tilt": "Move toward the northern dip pole and the field generally tilts downward. The horizontal component is smaller compared with the full field.",
    "pole": "At the northern magnetic dip pole, the field points straight down and its horizontal component is zero.",
    "compass": "A normal compass turns in a horizontal plane. Near a dip pole, the weak horizontal component makes headings unreliable.",
    "payoff": "The north-seeking end tilts down at the northern dip pole and up at the southern one.",
}
GLACIER_FACTS = {
    "hook": "Cracks near the outside of a glacier bend can reveal how the moving ice has stretched and sheared.",
    "flow": "A glacier flows downhill even though it is solid ice. Separate marks in the diagram let us follow its movement.",
    "bend": "As a valley glacier curves, paths through the ice differ across the channel. The strain can become uneven across the bend.",
    "stretch": "Near the outer margin, differences in motion can create shear and stretching. The brittle surface is where cracks can open.",
    "fracture": "A crevasse opens when the surface ice is pulled apart beyond what it can bear. The gap widens as the ice stretches.",
    "pattern": "Along a sheared margin, several diagonal cracks can form a staggered pattern. Their direction reflects the local deformation.",
    "payoff": "A bend can favor crevasses on the outside, but bed shape, valley walls and ice flow all influence the pattern.",
}
LOBSTER_FACTS = {
    "hook": "An American lobster can emerge soft from a shell that looks almost like a second lobster. This is molting.",
    "shell": "The lobster has a hard outer skeleton. To grow, it must shed the old covering, with a new soft one underneath.",
    "water": "The lobster takes in water. Expansion builds pressure against the old shell from the inside.",
    "split": "The old shell opens near the junction of the head and body section with the tail. That gap is the way out.",
    "exit": "The lobster pulls its body and limbs free and backs out. The empty shell is left behind.",
    "expand": "The new shell is still soft. As the lobster takes in water, the soft body can expand before the shell hardens.",
    "harden": "The new shell gradually hardens around the larger body. That is why shedding the old shell makes growth possible.",
}
PRODUCTIONS = {
    "piano-damper": ("How does a piano damper stop a vibrating string?", piano_damper_rig, PIANO_FACTS),
    "capstan": ("How did a capstan help sailors move heavy loads?", capstan_rig, CAPSTAN_FACTS),
    "ice-crystal": ("Why do ice crystals form hexagonal shapes?", ice_crystal_rig, ICE_FACTS),
    "ginkgo": ("Why does a ginkgo leaf turn yellow in autumn?", ginkgo_rig, GINKGO_FACTS),
    "iris": ("How does an iris control the light entering an eye?", iris_rig, IRIS_FACTS),
    "dune": ("How do sand dunes move across a desert?", dune_rig, DUNE_FACTS),
    "compass": ("Why does a compass dip near the poles?", compass_rig, COMPASS_FACTS),
    "glacier": ("Why do glacier crevasses open on bends?", glacier_bend_rig, GLACIER_FACTS),
    "lobster": ("How does a lobster shed its shell?", lobster_molt_rig, LOBSTER_FACTS),
}
MODEL_PROMPT = ("Write spoken narration for a 50-second educational short. Return seven lines of 18–23 words, "
                "one under each supplied beat key. Open with curiosity, end on the contrast. "
                "Only use the factual statements given. Use simple natural language and short clauses. "
                "No title, speaker tags, stage directions, production geometry, or unsupported claims.")


def compile_plan(script, title, rig):
    if set(script) != set(rig.BEATS) or any(not isinstance(line, str) for line in script.values()):
        raise ValueError("Expected exactly the seven typed animation beats")
    raw = {"title": title, "scenes": [{"index": i, "line": script[beat]}
                                     for i, beat in enumerate(rig.BEATS, 1)]}
    plan = compact_scene.plan(raw, ENTERTAINMENT_VERSION)
    for row, label in zip(plan["scenes"], rig.LABELS, strict=True):
        row["label"] = label
    plan["editorial_review"] = {"status": "manual_edited"}
    validate_technical_plan(plan, server.settings({"topic": title}), seven_scenes=True)
    scenes = compile_book(rig.scene_book(), 7)
    if not all(visual_check(scene)["passed"] for scene in scenes):
        raise ValueError("A deterministic beat failed subject motion")
    return plan, scenes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("draft", "stage"))
    parser.add_argument("rig", choices=tuple(PRODUCTIONS))
    args = parser.parse_args()
    title, rig, facts = PRODUCTIONS[args.rig]
    work = ROOT / ".scratch/production-recovery" / args.rig
    work.mkdir(parents=True, exist_ok=True)
    if args.mode == "draft":
        schema = object_schema({beat: {"type": "string"} for beat in rig.BEATS})
        result = qwen_json(work, "local-draft", MODEL_PROMPT, facts, schema, 640, model=MODEL)
        write(work / "draft.json", result)
        compile_plan(result, title, rig)
        return
    plan, scenes = compile_plan(json.loads((work / "reviewed.json").read_text()), title, rig)
    manifest = server.file_json(MANIFEST)
    job = (server.JOBS / manifest[title] if title in manifest else server.create_job({"topic": title}))
    for filename, value in (("scenegraph-approved.json", scenes), ("plan.json", plan)):
        path = job / filename
        if path.is_file() and server.file_json(path) != value:
            raise ValueError(f"Existing production artifact differs: {path}")
        if not path.is_file():
            write(path, value)
    manifest[title] = job.name
    write(MANIFEST, manifest)
    print(job.name, flush=True)


if __name__ == "__main__":
    main()
