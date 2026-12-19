"""Audition the render's exact audio processor against an existing video."""
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .acoustic_state import Crossing, blend_for, observe
from .audio import SR, aligned_offset, audio_info, diffuse_ir, ffmpeg, process, visible_escape
from .audit_audio import loudness, samples
from .engines import V14, Settings, World, mix
from physics import Event
from .reverb import PRESETS, render_ir, validate
from .storage import DATA, folder, number, physical, read, write


REFERENCE_VIDEO = V14/"exports/audio-v4-continuous/V14-continuous-acoustics.mp4"


def settings_for_preview(body):
    mode = body.get("mode", "sync")
    if mode not in {"hall","transition","sync"}:
        raise ValueError("Choose a preview mode.")
    clip = body.get("clip","reference")
    if clip != "reference":
        folder("jobs",clip)
    start=number(body.get("preview_start",0),0,85)
    end=number(body.get("preview_end",19.53),start+.5,min(start+20.,100.))
    return dict(mode=mode,clip=clip,preview_start=start,preview_end=end,
                alternate=validate(body.get("alternate")))


def path_for(config, temp):
    if config is None:
        return None, []
    uploaded = folder("impulses",config["ir"])/"impulse.wav" if config["ir"] else None
    if uploaded and not uploaded.is_file():
        raise ValueError("Upload the saved impulse response again before rendering.")
    path=temp/"selected-ir.wav"
    return path, render_ir(config,path,uploaded)


def impulse_key(config):
    if config and config["ir"]:
        info=read(folder("impulses",config["ir"])/"impulse.json")
        return info["sha256"]
    return None


def envelope(events, duration, acoustic, config):
    if config is None:
        return blend_for(events,duration,acoustic["attack"],acoustic["release"])
    return blend_for(events,duration,config["attack"],config["release"],config["curve"],config["persistence"])


def run_preview(request, p, config, acoustic, source, asset, directory, temp, cached, version, status):
    from .storage import digest
    mode=request["mode"]
    start=request["preview_start"]
    stop=request["preview_end"]
    clip_base=0.
    clip_limit=85.
    visual_url=None
    fps=p["fps"]
    selected=config
    if mode=="sync":
        if request["clip"]=="reference":
            clip_base=2144/60
            clip_limit=(3316-2144)/60
            selected=Settings(**read(V14/"exports/v14-reference-matched-1080p.json")["settings"])
            fps=60
            visual_url="/api/physics/reverb-reference"
        else:
            ident=request["clip"]
            job=folder("jobs",ident)
            state=read(job/"state.json")
            if state["status"]!="completed" or state["kind"] not in {"preview","ending","render","motion"}:
                raise ValueError("Choose a completed simulation video.")
            meta=read(job/"metadata.json")
            selected=Settings(**meta["settings"])
            clip_base=meta["clip_first_frame"]/60
            clip_limit=meta["duration"]
            fps=meta["fps"]
            visual_url=f"/api/physics/jobs/{ident}/media"
    elif mode=="hall":
        # Hall-only interval is relative to selected music start.
        clip_limit=min(85,asset["duration"]-p["start"])
    if stop>clip_limit+.00001:
        raise ValueError(f"The chosen preview ends at {clip_limit:.3f}s. Reduce its end time.")
    first=round((clip_base+start)*SR)
    requested_end=round((clip_base+stop)*SR)/SR
    offset=p["start"]
    endpoint=min(asset["duration"],p["end"] or asset["duration"])
    status("Preparing reverb audition")
    events=[]
    simulation_events=[]
    if mode!="hall":
        # The complete trajectory is used for the same short-excursion adaptation
        # as the export, even when the next transition falls outside the preview.
        if mode=="sync" and request["clip"]=="reference":
            timeline=read(V14/"exports/v14-reference-matched-1080p.json")
            full_duration=timeline["end_frame_exclusive"]/60
            final=timeline["visible_escape_frame"]/60
        elif mode=="sync":
            full_duration=meta.get("full_duration",clip_base+clip_limit)
            final=meta.get("timing",{}).get("visible_escape") if meta.get("timing") else None
        else:
            full_duration=85
            final=None
        until=max(full_duration,requested_end)
        def scan(path):
            _, crossings, observed=observe(selected,until,World)
            clearance=next(e.time for e in reversed(observed.events) if e.kind=="pass") if observed.remaining==0 else None
            write(path,dict(events=[asdict(e) for e in crossings],clearance=clearance,
                            simulation_events=[asdict(e) for e in observed.events]))
        clock=read(cached(DATA/"cache","enclosure-"+digest([version,physical(selected),until]),"json",scan))
        events=[Crossing(**item) for item in clock["events"]]
        clearance=clock["clearance"]
        simulation_events=clock["simulation_events"]
        if clearance is not None:
            if final is None:
                import math
                final=math.ceil(clearance*fps)/fps
            if mode!="sync" or request["clip"]!="reference":
                full_duration=max(full_duration if mode=="sync" else 0, final+p["tail"])
        if p["sync"]=="align":
            if final is None:
                raise ValueError("No verified final escape is available to align this audition.")
            offset=aligned_offset(p["climax"],final,p["start"],endpoint,full_duration)
    if requested_end+offset>endpoint+.00001:
        raise ValueError("Extend the selected song segment to cover the preview interval.")
    # Render enough future audio to keep limiter/endpoint fades equivalent to
    # an export, then cut the audition at exact samples.
    process_end=min(endpoint-offset,
                    max(requested_end,min(requested_end+.20,full_duration)) if mode!="hall" else requested_end+.20)
    last=round(requested_end*SR)
    effects=None
    if mode!="hall" and p["effects"]:
        effects=temp/"effects.wav"
        mix([Event(**e) for e in simulation_events if e["time"]<full_duration],
            full_duration,effects,selected.seed,final is not None)
    comparison={}
    status("Rendering A/B reverb")
    bypass = dict(PRESETS["Dry / No Reverb"]["settings"])
    for field in ("attack","release","curve","persistence"):
        bypass[field]=(p["reverb"] or acoustic).get(field,bypass[field])
    for label,c in (("A",p["reverb"]),("B",request["alternate"]),("Dry",bypass)):
        work=temp/label
        work.mkdir()
        ir, decay=path_for(c,work)
        if not decay and acoustic["hall"]:
            baseline=work/"baseline-ir.wav"
            diffuse_ir(baseline, acoustic["hall"])
            values=samples(baseline)
            remaining=np.cumsum(np.sum(values[::-1]**2,axis=1))[::-1]
            decay=[[i/SR,float(10*np.log10(max(remaining[i]/remaining[0],1e-8)))]
                   for i in np.linspace(0,len(values)-1,96).astype(int)]
        wet_settings={**acoustic,"hall_model":"diffuse","hall":1 if ir else acoustic["hall"]}
        blend=envelope(events,max(full_duration,process_end),wet_settings,c) if mode!="hall" else None
        if blend is not None:
            blend=blend[:round(process_end*SR)]
        key=digest([version,asset["sha256"],offset,first,last,process_end,mode,wet_settings,c,impulse_key(c),
                    [asdict(e) for e in events],p["effects"] if effects else 0,physical(selected) if effects else None])
        def generate(out):
            full=work/"full.wav"
            process(source,full,offset=offset,duration=process_end,settings=wet_settings,
                    mode="revealed" if mode=="hall" else "transition",blend=blend,hall_ir=ir,
                    effects=effects,effect_volume=p["effects"])
            ffmpeg("-n","-i",full,"-af",f"atrim=start_sample={first}:end_sample={last},asetpts=PTS-STARTPTS",
                   "-c:a","pcm_s24le",out)
        wav=cached(DATA/"cache","reverb-"+key,"wav",generate)
        output=directory/f"reverb-{label}.wav"
        import os
        os.link(wav,output)
        measure=loudness(output)
        mixed=blend[first:last] if blend is not None else None
        comparison[label]=dict(**measure,decay=decay,blend=mixed[::480].tolist() if mixed is not None else None)
    return dict(tracks=comparison,mode=mode,duration=(last-first)/SR,video=visual_url,video_start=first/SR-clip_base,
                source_start=offset+first/SR,crossings=[dict(asdict(e),time=e.time-first/SR) for e in events if e.time<=requested_end])
