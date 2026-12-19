"""Guarded full-length marker demos on the already-verified V14 trajectory."""
import argparse
import fcntl
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .acoustic_state import blend_for, observe
from .audio import SR, audio_info, ffmpeg, mux, process, profile, verify, video_digest
from .audit_audio import aligned, loudness, samples
from .engines import ROOT, Settings, World
from .music_sync import best_offset
from .reverb import PRESETS, render_ir, validate
from .reverb_gallery import FULL
from .storage import read, write


def onset_clock(source):
    pcm=np.frombuffer(ffmpeg("-i",source,"-ac",1,"-ar",SR,"-f","f32le","-",capture=True),"<f4")
    window=1440
    step=240
    output=[]
    for start in range(0,len(pcm)-window,step*1500):
        segment=pcm[start:start+step*1500+window-1]
        frames=np.lib.stride_tricks.sliding_window_view(segment,window)[::step]
        output.extend(np.log1p(np.abs(np.fft.rfft(frames*np.hanning(window),axis=1))).mean(axis=1))
    return np.asarray(output)


def build(source,output):
    if audio_info(source)["duration"]<110:
        raise ValueError("The song is too short for the selected tests.")
    with (ROOT/"factory/generation.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        meta=read(FULL.with_suffix(".json"))
        duration=meta["end_frame_exclusive"]/60
        _,changes,_=observe(Settings(**meta["settings"]),duration,World)
        crossings=[dict(kind="outward" if e.outside else "inward",time=e.time)
                   for e in changes if e.ring is not None]
        crossings.append(dict(kind="final",time=meta["visible_escape_frame"]/60))
        crossings.sort(key=lambda e:e["time"])
        blend=blend_for(changes,duration)
        energy=onset_clock(source)
        flux=np.maximum(0,np.diff(energy,prepend=energy[0]))
        output.mkdir(parents=True,exist_ok=False)
        digest=video_digest(FULL)
        report=[]
        for name,nominal,selected,hall in (
            ("01-early-accents",22.4,[1.18,2.87,17.846,55.26],"Soft Hall"),
            ("02-midsection-returns",34.9,[25.59,27.64,36.63,38.12,55.26],"Large Warm Hall"),
            ("03-late-payoff",49.7,[38.30,44.29,46.07,54.17,55.26],"Dreamy Hall"),
        ):
            targets=[]
            for t in selected:
                event=min(crossings,key=lambda e:abs(e["time"]-t))
                guess=nominal+event["time"]
                first,last=round((guess-.015-.018)*200),round((guess-.015+.018)*200)+1
                center=(first+int(np.argmax(flux[first:last])))/200+.015
                targets.append(dict(kind=event["kind"],time=center,
                                    tolerance=.04,priority=2. if event["kind"]=="final" else 1.))
            fit=best_offset(targets,crossings,max(0,nominal-.3),nominal+.3,60)
            if fit is None:
                raise ValueError("No compatible song offset.")
            with TemporaryDirectory(dir=output) as d:
                temp=Path(d)
                ir=temp/"hall.wav"
                render_ir(validate(PRESETS[hall]["settings"]),ir)
                pcm=temp/"audio.wav"
                timing=process(source,pcm,offset=fit["offset"],duration=duration,
                               settings=profile("Diffuse Hall (Review)",{}),blend=blend,hall_ir=ir)
                video=output/(name+".mp4")
                mux(FULL,pcm,video)
                info=verify(video,duration)
                stream=next(s for s in info["streams"] if s["codec_type"]=="video")
                encoded=aligned(samples(video),samples(pcm),slice(48000,48000*5))
                if video_digest(video)!=digest or encoded["reference_delay_samples"]!=0 or int(stream["nb_frames"])!=3532:
                    raise ValueError("Visual packet or encoded clock verification failed.")
                fit.update(name=name,path=video.name,profile=hall,audio=timing,frames=3532,fps=60,
                           seconds=duration,video_digest=digest,alignment=encoded,**loudness(video))
                report.append(fit)
                write(output/"marker-results.json",report)
                print(name,fit["within_frame"],len(targets),[r["error_ms"] for r in fit["markers"]],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("music",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    build(args.music,args.output)
