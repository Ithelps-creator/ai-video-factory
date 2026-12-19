"""Measure encoded reveal contrast and compare against the user-approved audition."""
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

from .audio import SR, ffmpeg, process, probe


def samples(path):
    return np.frombuffer(ffmpeg("-i", path, "-vn", "-ac", "2", "-ar", SR,
                                "-f", "f32le", "-", capture=True), "<f4").reshape(-1, 2)


def metrics(signal):
    fft = np.fft.rfft(signal*np.hanning(len(signal))[:, None], axis=0)
    energy = np.sum(np.abs(fft)**2, axis=1)
    hz = np.fft.rfftfreq(len(signal), 1/SR)
    return dict(rms_dbfs=float(10*np.log10(np.mean(signal**2))),
                high_ratio=float(energy[hz>=1200].sum()/energy.sum()),
                low_ratio=float(energy[hz<=250].sum()/energy.sum()),
                longest_quiet_block_s=quiet(signal),
                stereo_side=float(np.linalg.norm(signal[:, 0]-signal[:, 1])/np.linalg.norm(signal)))


def quiet(signal):
    blocks = signal[:len(signal)//480*480].reshape(-1,480,2)
    longest=run=0
    for value in np.mean(blocks**2, axis=(1,2)):
        run = run+1 if value<1e-8 else 0
        longest=max(longest,run)
    return longest/100


def loudness(path):
    p = subprocess.run(["ffmpeg","-nostdin","-hide_banner","-i",str(path),"-vn","-af",
                        "ebur128=peak=true","-f","null","-"], capture_output=True,text=True,check=True)
    summary=p.stderr.rsplit("Summary:",1)[-1]
    return dict(lufs=float(re.search(r"I:\s*(-?[\d.]+) LUFS",summary)[1]),
                dbtp=float(re.search(r"Peak:\s*(-?[\d.]+) dBFS",summary)[1]))


def aligned(reference, actual, section):
    left = reference[section, 0].astype(float)
    right = actual[section, 0].astype(float)
    size = 1<<(2*len(left)-1).bit_length()
    correlation = np.fft.irfft(np.fft.rfft(left, size)*np.conj(np.fft.rfft(right, size)), size)
    lags = np.arange(-960, 961)
    lag = int(lags[np.argmax(correlation[lags])])
    if lag >= 0:
        left, right = left[lag:], right[:len(right)-lag]
    else:
        left, right = left[:len(left)+lag], right[-lag:]
    return dict(pearson=float(np.corrcoef(left, right)[0, 1]), reference_delay_samples=lag)


def main():
    source, approved = map(Path,sys.argv[1:3])
    here=Path(__file__).resolve().parents[2]/"simulations/ring-v14/exports"
    v14=here/"v14-reference-matched-1080p.json"
    meta=json.loads(v14.read_text())
    escape=meta["simulation"]["final_escape"]
    at=round(escape*SR)
    report=dict(escape=escape, first_visible_frame=meta["visible_escape_frame"],
                reveal_sample=at, full_hall_sample=at+round(.65*SR))
    approved_pcm=samples(approved)
    with TemporaryDirectory() as d:
        tmp=Path(d)
        production=tmp/"production.wav"
        process(source,production,offset=35,duration=20,escape=10)
        actual=samples(production)
        sections={"trapped":slice(SR,8*SR),"transition":slice(10*SR,11*SR),"hall":slice(12*SR,19*SR)}
        report["approved_reference_correlation"]={k:aligned(approved_pcm,actual,v) for k,v in sections.items()}
        for name in ("reference-matched","zoom30"):
            video=here/f"v14-{name}-audio-v2.mp4"
            stream=next(x for x in probe(video)["streams"] if x["codec_type"]=="audio")
            pcm=samples(video)
            before=pcm[at-4*SR:at-SR]
            after=pcm[at+SR:at+3*SR]
            report[name]=dict(seconds=float(stream["duration"]),rate=stream["sample_rate"],
                              channels=stream["channels"],before=metrics(before),after=metrics(after),**loudness(video))
        if "--comparison" in sys.argv[3:]:
            sys.path.append(str(here.parent))
            from music import decode_music, write_music
            count=round(meta["end_frame_exclusive"]/meta["fps"]*SR)
            old=tmp/"old.wav"
            write_music(old,decode_music(source,count,35),escape)
            new=here/"v14-audio-v2-ending.wav"
            ffmpeg("-n","-ss",escape-4,"-i",old,"-i",new,
                   "-filter_complex","[0:a][1:a]concat=n=2:v=0:a=1[out]",
                   "-map","[out]","-c:a","pcm_s16le",here/"v14-audio-comparison-old-then-new.wav")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
