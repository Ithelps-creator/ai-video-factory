"""Pitch-preserving configurable retime of the original voice, mix, and scene clock."""
import argparse
import json
import re
from pathlib import Path
import subprocess
import wave

ROOT = Path(__file__).resolve().parents[2]/"remotion-project/public"


def bind_process_cues(animation, shot):
    """Resolve optional words against the retimed speech cues for this shot."""
    if not animation or "process" not in animation:
        return animation
    process = animation["process"]
    duration = shot["endMs"] - shot["startMs"]
    if duration <= 0:
        return animation
    cues = {}
    for word in shot["words"]:
        at = max(0, min(1, (word["startMs"] - shot["startMs"]) / duration))
        for token in re.findall(r"[a-z]+", word["text"].lower()):
            cues.setdefault(token, at)

    def timed(action, lead, *, extend_to=None):
        start, end = action["timing"]
        if action.get("cue") in cues:
            # Let the action develop into the spoken word and leave time for its result.
            limit = end if extend_to is None else max(end, extend_to)
            start = max(start, min(cues[action["cue"]] - lead, limit - .34))
            if start > end - .34:
                end = min(limit, start + .34)
        return {**action, "timing": [start, end]}

    if process["setting"] == "optics":
        start, end = process["timing"]
        # Align the first contact with its spoken action. The fiber ray moves
        # at a uniform speed, so its first leg takes a share of the total run.
        contact = .36
        if process["target"]["material"] == "optical-fiber":
            origin, wall, *_, exit_point = process["rays"][0]
            contact = .8 * (wall[0] - origin[0]) / (exit_point[0] - origin[0])
        lead = (end - cues.get(process.get("cue"), start)) * contact / (1 - contact)
        process = timed(process, lead)
        if process.get("focusCue") in cues:
            start, end = process["timing"]
            at = (cues[process["focusCue"]] - start) / (end - start)
            # The incoming leg ends at .36 and the ray reaches full length at .8.
            process["focusTravel"] = min(.88, max(.38, (at - .36) / .44))
        if "wideView" in process:
            wide = process["wideView"]
            start, end = process["timing"]
            impact = start + .36 * (end - start)
            at = cues.get(wide["cue"], wide["at"])
            process["wideView"] = {**wide, "at": min(.86, max(.56, impact + .18, at))}
    elif process["setting"] == "dog-recognition":
        start, end = process["timing"]
        at = cues.get(process["cue"], process["recognitionAt"])
        process["recognitionAt"] = max(start + .16, min(end - .20, at))
    elif process["setting"] == "drink-and-sleep":
        start, end = process["timing"]
        sleep = max(start + .14, min(end - .16, cues.get(process["sleepCue"], process["sleepAt"])))
        start = max(start, min(sleep - .14, cues.get(process["cue"], start)))
        process = {**process, "timing": [start, end], "sleepAt": sleep}
    elif process["setting"] in {
        "pendulum-comparison", "eccentric-cam", "sea-voyage", "freezing-front", "trail-traverse",
        "human-to-swine",
    }:
        if process.get("stormCue") in cues:
            process["stormAt"] = max(.15, min(.85, cues[process["stormCue"]]))
        if "courseAt" in process:
            at = max(.25, min(.84, cues.get(process["cue"], process["courseAt"])))
            process["courseAt"] = at
            process["stormAt"] = min(at, process["stormAt"])
        elif process.get("landfall"):
            start, end = process["timing"]
            destination = cues.get(process["cue"], end)
            process["timing"] = [start, min(.88, max(start + .34, destination))]
        else:
            process = timed(process, 0)
            if (process["setting"] == "human-to-swine" and process.get("cue") in cues
                    and process.get("resultCue") in cues):
                start, end = process["timing"]
                result = cues[process["resultCue"]]
                if start < result < end:
                    process["timing"] = [start, max(start + .34, result)]
    elif process["setting"] == "pulley":
        if process.get("view") == "strand-forces":
            process = timed(process, .10, extend_to=.58)
            end = process["timing"][1]
            process["forceAt"] = min(.84, max(end, cues.get(process["forceCue"], .58)))
        else:
            process = timed(process, .04, extend_to=.97)
    elif process["setting"] in {"lever", "gear-pair", "rack-and-pinion"}:
        process = timed(process, .04)
        if process.get("torqueCue") in cues:
            process["torqueAt"] = cues[process["torqueCue"]]
    elif process["setting"] == "liquid-level":
        process = {**process, "level": timed(process["level"], .045)}
    else:
        streams = []
        for stream in process["streams"]:
            bound = timed(stream, .16)
            transform = stream.get("transformCue")
            start, end = bound["timing"]
            if "routeFill" in process:
                arrival = cues.get(process["routeFill"]["cue"], end)
                end = min(.85, max(start + .18, arrival))
                bound["timing"] = [start, end]
            if transform in cues:
                # Begin changing size just before the spoken transformation.
                bound["transformAt"] = max(0, min(.82, (cues[transform] - .06 - start) / (end - start)))
            if "cooling" in stream:
                cooling = stream["cooling"]
                at = cooling["at"]
                if cooling["cue"] in cues:
                    at = (cues[cooling["cue"]] - start) / (end - start)
                bound["cooling"] = {**cooling, "at": min(.86, max(bound.get("transformAt", 0), at))}
            streams.append(bound)
        process = {**process, "streams": streams}
        if "grade" in process:
            grade = process["grade"]
            at = cues[grade["cue"]] if grade["cue"] in cues else grade["at"]
            process["grade"] = {**grade, "at": min(.85, at)}
        if "cutaway" in process:
            process["cutaway"] = timed(process["cutaway"], .045)
        if "flowRelease" in process:
            release = process["flowRelease"]
            at = cues[release["cue"]] - .18 if release["cue"] in cues else release["at"]
            process["flowRelease"] = {**release, "at": max(.08, min(.32, at))}
        for action in ("bridgeTrace", "pressureTrace"):
            if action not in process:
                continue
            trace = process[action]
            at = cues.get(trace["cue"], trace["at"])
            process[action] = {**trace, "at": max(.12, min(.82, at))}
        if process["setting"] == "cooling":
            cooling = process["cooling"]
            at = cues.get(cooling["cue"], cooling["at"])
            at = max(.08, min(.92, at))
            process["cooling"] = {**cooling, "at": at}
            for stream in streams:
                if stream.get("form") != "droplet":
                    continue
                planned_start, end = stream["timing"]
                if stream.get("cue") not in cues and planned_start >= at:
                    continue
                # Keep condensation after the threshold, even if cue order is noisy.
                start = max(at, min(.92, cues.get(stream.get("cue"), planned_start)))
                stream["timing"] = [start, min(1, max(end, start + .14))]
    labels = [
        {**label, "at": cues[label["cue"]]} if label.get("cue") in cues else label
        for label in process.get("labels", [])
    ]
    return {**animation, "process": {**process, "labels": labels}}


def bind_sequence_cues(shots, directions, fps):
    """Carry a settled movable wheel into its immediately following force view."""
    previous = None
    for shot in shots:
        animation = bind_process_cues(directions.get(shot["id"]), shot)
        shot["animation"] = animation
        process = (animation or {}).get("process", {})
        if (
            previous and animation and animation.get("blendMs") == 0
            and process.get("setting") == "pulley" and process.get("view") == "strand-forces"
            and previous["endMs"] == shot["startMs"]
        ):
            prior = (previous.get("animation") or {}).get("process", {})
            if prior.get("setting") == "pulley" and prior["mount"] == "movable" and not prior.get("view"):
                # Use the preceding shot's last visible frame on the Remotion clock.
                start_frame = (previous["startMs"] * fps + 500) // 1000
                cut_frame = (shot["startMs"] * fps + 500) // 1000
                duration_frames = (previous["endMs"] - previous["startMs"]) * fps / 1000
                if cut_frame - start_frame - 1 >= prior["timing"][1] * duration_frames:
                    shot["animation"] = {**animation, "process": {**process, "holdPreviousLift": True}}
        previous = shot


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("timeline",type=Path)
    ap.add_argument("scene_config",type=Path)
    ap.add_argument("output",type=Path)
    ap.add_argument("--speed",type=float,default=1.15)
    args=ap.parse_args()
    if not .5 <= args.speed <= 2:
        ap.error("speed must be between 0.5 and 2")
    timeline=json.loads(args.timeline.read_text())
    config=json.loads(args.scene_config.read_text())
    root=ROOT/timeline["slug"]
    audio=root/"motion/mix.wav"
    audio.parent.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg","-v","error","-y","-i",str(root/"mix.wav"),
                    "-af",f"atempo={args.speed}","-c:a","pcm_s16le",str(audio)],check=True)
    with wave.open(str(audio)) as wav:
        actual=wav.getnframes()/wav.getframerate()
    fps=timeline["fps"]
    frame_count=round(actual*fps)
    original=timeline["duration"]
    timeline.update(duration=frame_count/fps, audio="motion/mix.wav", openingSeconds=1.72,
                    narrationSpeed=args.speed)
    def ms(value):
        return round(value*actual/original)
    for shot in timeline["shots"]:
        shot.update(startMs=ms(shot["startMs"]),endMs=ms(shot["endMs"]))
        for word in shot["words"]:
            word.update(startMs=ms(word["startMs"]),endMs=ms(word["endMs"]))
    timeline["shots"][-1]["endMs"]=round(timeline["duration"]*1000)
    bind_sequence_cues(timeline["shots"], config["shots"], fps)
    args.output.write_text(json.dumps(timeline,indent=2)+"\n")
    print(f"{frame_count} frames; {timeline['duration']:.3f}s; {args.speed:.2f}x")


if __name__=="__main__":
    main()
