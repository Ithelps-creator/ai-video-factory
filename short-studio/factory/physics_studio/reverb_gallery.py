"""Build comparable reverb exports without touching the approved V14 visuals."""
import argparse
from dataclasses import asdict
import fcntl
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time

import numpy as np

from .acoustic_state import blend_for, observe
from .audio import SR, audio_info, ffmpeg, mux, process, profile, verify, video_digest
from .audit_audio import aligned, loudness, samples
from .engines import ROOT, V14, Settings, World
from .reverb import PRESETS, render_ir, validate
from .storage import read, write

GALLERY = V14/"exports/reverb-gallery"
SHORT = V14/"exports/audio-v4-continuous"
FULL = V14/"exports/v14-reference-matched-1080p.mp4"
FULL_NAMES = {"Soft Hall", "Large Warm Hall", "Dreamy Hall"}
CATS = {
    "Hall": "Hall", "Room": "Room", "Large spaces": "Large Spaces", "Other": "Other",
    "Classic and creative": "Creative",
}


def category(name):
    if name in {"Plate","Spring"}:
        return "Classic"
    return CATS[PRESETS[name]["category"]]


def slug(name):
    return re.sub(r"[^a-z0-9]+","-",name.lower()).strip("-")


def directory():
    if not (GALLERY/"gallery.json").is_file():
        return {"samples": [], "unsupported": ["Shimmer"]}
    return read(GALLERY/"gallery.json")


def render_one(source, name, config, full, envelope, start, count, original, visual_hash, reference, temp):
    began=time.monotonic()
    id=("full-" if full else "")+slug(name)
    relative=Path("Full Length" if full else category(name))/(id+".mp4")
    output=GALLERY/relative
    if output.exists():
        raise FileExistsError(f"Existing export preserved: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    ir=temp/"impulse.wav"
    render_ir(config,ir)
    track=temp/"complete.wav"
    settings=profile("Diffuse Hall (Review)",{})
    process(source, track, offset=35,duration=len(envelope)/SR,settings=settings,blend=envelope,hall_ir=ir)
    excerpt=temp/"excerpt.wav"
    ffmpeg("-n","-i",track,"-af",f"atrim=start_sample={start}:end_sample={start+count},asetpts=PTS-STARTPTS",
           "-c:a","pcm_s24le",excerpt)
    pcm=samples(excerpt)
    trapped=envelope[start:start+count]==0
    difference=np.max(np.abs(pcm[trapped]-reference[trapped]))
    if difference>2/8388608:
        raise ValueError(f"{id} changed the settled muffled audio ({difference}).")
    staged=temp/"sample.mp4"
    mux(original,excerpt,staged)
    probe=verify(staged,count/SR)
    video=next(s for s in probe["streams"] if s["codec_type"]=="video")
    if (video_digest(staged)!=visual_hash or int(video["nb_frames"])!=round(count/SR*60)
            or (video["width"],video["height"],video["avg_frame_rate"])!=(1080,1920,"60/1")):
        raise ValueError(f"{id} failed video preservation or exact frame verification.")
    encoded=samples(staged)
    match=aligned(encoded,pcm,slice(SR, min(5*SR,count-SR//2)))
    info=loudness(staged)
    if match["reference_delay_samples"]!=0 or info["dbtp"]>=0:
        raise ValueError(f"{id} has audio drift or a true-peak overload.")
    staged.replace(output)
    return dict(id=id,name=name,category="Full Length" if full else category(name),path=str(relative),
                duration=count/SR,frames=int(video["nb_frames"]),fps=60,resolution=[1080,1920],
                **info, alignment=match, trapped_samples=int(trapped.sum()),
                max_trapped_delta=float(difference), elapsed=round(time.monotonic()-began,2),
                video_sha256=visual_hash.split("=")[-1],
                blend_sha256=hashlib.sha256(envelope[start:start+count].tobytes()).hexdigest(),
                source_offset=35+start/SR)


def build(source, only):
    if audio_info(source)["duration"]<94:
        raise ValueError("Original music must cover offset 35 plus the entire V14 video.")
    with (ROOT/"factory/generation.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        GALLERY.mkdir(exist_ok=True)
        report=directory()
        for full in (False,True):
            if only and only!=("full" if full else "short"):
                continue
            if full:
                meta=read(FULL.with_suffix(".json"))
                end=meta["end_frame_exclusive"]/60
                _,events,world=observe(Settings(**meta["settings"]),end,World)
                if [asdict(e) for e in world.events if e.time<end]!=meta["events"]:
                    raise ValueError("Acoustic replay disagrees with V14 visual event metadata.")
                blend=blend_for(events,end)
                start=0
                original=FULL
            else:
                with np.load(SHORT/"timeline-data.npz") as data:
                    start=round(float(data["start"])*SR)
                    clip=data["blend"]
                blend=np.zeros(start+len(clip),np.float32)
                blend[start:]=clip
                original=SHORT/"V14-continuous-acoustics.mp4"
            count=len(blend)-start
            visual_hash=video_digest(original)
            with TemporaryDirectory(dir=GALLERY) as d:
                if full:
                    path=Path(d)/"control.wav"
                    process(source,path,offset=35,duration=count/SR,
                            settings=profile("Diffuse Hall (Review)",{}),blend=np.zeros_like(blend))
                else:
                    path=SHORT/"V14-constant-muffled-control.wav"
                reference=samples(path)[:count]
                for name, preset in PRESETS.items():
                    if not preset.get("settings") or full and name not in FULL_NAMES:
                        continue
                    id=("full-" if full else "")+slug(name)
                    if any(s["id"]==id for s in report["samples"]):
                        continue
                    with TemporaryDirectory(dir=GALLERY) as staging:
                        item=render_one(source,name,validate(preset["settings"]),full,blend,start,count,original,
                                        visual_hash,reference,Path(staging))
                    report["samples"].append(item)
                    write(GALLERY/"gallery.json",report)
                    print(item["id"],item["path"],item["elapsed"],item["lufs"],item["dbtp"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("music",type=Path)
    parser.add_argument("--only",choices=["full","short"])
    args=parser.parse_args()
    build(args.music,args.only)
