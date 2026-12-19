"""Mix independent hall paths against a section design or actual enclosure."""
import wave

import numpy as np

from .audio import SR, process
from .acoustic_state import blend_for
from .reverb_jobs import path_for
from .storage import digest


def hall_at(sections, time):
    start = 0.
    choices = []
    for part in sections:
        stop = part["end"]
        if part["effect"] == "spacious":
            choices.append((max(start-time, time-stop, 0), part["reverb"]))
            if start <= time < stop:
                return part["reverb"]
        start = stop
    return min(choices,key=lambda choice:choice[0])[1] if choices else None


def physical_blend(events, duration, sections):
    config = None
    def settings(event):
        nonlocal config
        if event.outside:
            config = hall_at(sections,event.time)
        if config is None:
            return .65,.65,"cosine",0
        return config["attack"],config["release"],config["curve"],config["persistence"]
    return blend_for(events,duration,settings_for=settings)


def arrangement_audio(source, out, offset, duration, settings, sections, work, actual=None):
    count = round(duration*SR)
    inside_file = work/"inside.wav"
    process(source, inside_file, offset=offset, duration=duration, settings=settings, mode="muffled")

    def samples(path):
        with wave.open(str(path)) as reader:
            raw = np.frombuffer(reader.readframes(count), dtype=np.uint8).reshape(-1, 3)
            pcm = (raw[:, 0].astype(np.int32)<<8) | (raw[:, 1].astype(np.int32)<<16) | (raw[:, 2].astype(np.int32)<<24)
            return pcm.reshape(-1, 2).astype(np.float32)

    inside = samples(inside_file)
    total = inside.copy()
    previous = 0
    groups = {}
    for index,part in enumerate(sections):
        end = min(count, round(part["end"]*SR))
        if end > previous and (part["effect"] == "spacious" or actual is not None):
            cfg = part["reverb"] if part["effect"] == "spacious" else None
            key = digest(cfg)
            before = index>0 and sections[index-1]["effect"]=="spacious"
            after = index+1<len(sections) and sections[index+1]["effect"]=="spacious"
            groups.setdefault(key, (cfg, []))[1].append((previous, end, (before,after)))
        previous = end
    adjacent = any(left["effect"]==right["effect"]=="spacious" for left,right in zip(sections,sections[1:]))
    if actual is None and adjacent:
        actual = np.zeros(count, dtype=np.float32)
        start = 0
        for index,part in enumerate(sections):
            stop = min(count,round(part["end"]*SR))
            if part["effect"]=="spacious" and stop>start:
                actual[start:stop] = 1
                fade = min((stop-start)//2,round(.65*SR))
                if fade and (not index or sections[index-1]["effect"]!="spacious"):
                    actual[start:start+fade] *= np.sin(np.linspace(0,np.pi/2,fade))**2
                if fade and (index+1==len(sections) or sections[index+1]["effect"]!="spacious"):
                    actual[stop-fade:stop] *= np.cos(np.linspace(0,np.pi/2,fade))**2
            start = stop
    if actual is not None:
        groups.clear()
        bounds = np.flatnonzero(np.diff(np.r_[False, actual > 0, False]))
        switches = [(round(left["end"]*SR), right["reverb"]) for left,right in zip(sections,sections[1:])
                    if left["effect"] == right["effect"] == "spacious" and left["reverb"] != right["reverb"]]
        for start, end in bounds.reshape(-1, 2):
            cfg = hall_at(sections,start/SR)
            cursor = start
            incoming = 0
            cuts = [(pivot,cfg) for pivot,cfg in switches if start < pivot < end]
            for i,(pivot,next_cfg) in enumerate(cuts):
                if cfg == next_cfg:
                    continue
                next_cut = cuts[i+1][0] if i+1<len(cuts) else end
                fade = min(round(.65*SR),next_cut-pivot)
                groups.setdefault(digest(cfg), (cfg, []))[1].append((cursor,pivot+fade,(incoming,fade)))
                cursor = pivot
                incoming = fade
                cfg = next_cfg
            groups.setdefault(digest(cfg), (cfg, []))[1].append((cursor,end,(incoming,0)))
    for key, (cfg, spans) in groups.items():
        branch_dir = work/key
        branch_dir.mkdir(exist_ok=True)
        impulse, _ = path_for(cfg, branch_dir)
        branch = branch_dir/"hall.wav"
        process(source, branch, offset=offset, duration=duration, mode="revealed", hall_ir=impulse,
                settings={**settings, "hall_model":"diffuse", **({"hall":1} if impulse else {})})
        hall = samples(branch)
        # Retain one hall for each actual excursion through its closing tail.
        for start, end, effect in spans:
            if actual is None:
                before,after=effect
                opening = min((end-start)//2, round(.65*SR))
                closing = min((end-start)//2, round(.65*SR))
                blend = np.ones(end-start, dtype=np.float32)
                if opening and not before:
                    blend[:opening] *= np.sin(np.linspace(0, np.pi/2, opening))**2
                if closing and not after:
                    blend[-closing:] *= np.cos(np.linspace(0, np.pi/2, closing))**2
            else:
                blend = actual[start:end].copy()
                entering,leaving = effect
                if entering:
                    blend[:entering] *= np.sin(np.linspace(0,np.pi/2,entering))**2
                if leaving:
                    blend[-leaving:] *= np.cos(np.linspace(0,np.pi/2,leaving))**2
            total[start:end] += (hall[start:end]-inside[start:end])*blend[:,None]
    with wave.open(str(out), "wb") as writer:
        writer.setparams((2, 4, SR, 0, "NONE", ""))
        writer.writeframes(np.clip(np.rint(total), -2147483648, 2147483520).astype("<i4").tobytes())
