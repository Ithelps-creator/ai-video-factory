"""Bounded, deterministic stereo impulse designs for the local Reverb Studio."""
from math import isfinite

import numpy as np

from .audio import SR, ffmpeg
from .soft_hall_review import HALLS, impulse as v5_impulse, write_ir

LIMITS = {
    "mix": (0., .35, .005), "intensity": (0., 1.5, .05),
    "decay": (.12, 4., .01), "size": (.5, 1.6, .05), "predelay": (0., .12, .001),
    "early": (0., 1., .05), "diffusion": (.1, 1., .05),
    "hf_damp": (.15, 1., .01), "lf_damp": (.25, 1., .01),
    "low_cut": (20., 500., 5), "high_cut": (900., 13000., 100),
    "width": (0., 1., .02), "gain": (-9., 3., .25),
    "attack": (.014, 2.0, .001), "release": (.025, 2.0, .001), "persistence": (0., .3, .005),
}
BASE = dict(mix=.09, intensity=1., decay=1.25, size=1., predelay=.016,
            early=.36, diffusion=.72, hf_damp=.42, lf_damp=.83,
            low_cut=55, high_cut=4200, width=.58, gain=0, attack=.055,
            release=.105, persistence=0, curve="cosine", ir=None)
PRESETS = {"Current production": {"category":"Other", "supported": True, "settings": None}}


def add(category, name, model, decay, predelay, cutoff, mix, size, early, diffusion, hf, width):
    PRESETS[name] = {"category": category, "supported": True, "settings": {
        **BASE, "preset": name, "model": model, "decay": decay, "predelay": predelay,
        "high_cut": cutoff, "mix": mix, "size": size, "early": early, "diffusion": diffusion,
        "hf_damp": hf, "width": width}}


for category, definitions in {
    "Hall": [
        ("Soft Hall","v5",1.25,.016,4200,.076,1,.36,.72,.53/1.25,.58),
        ("Large Warm Hall","v5",2.05,.024,3000,.09,1,.36,.72,.70/2.05,.71),
        ("Dreamy Hall","v5",2.50,.030,3600,.112,1,.36,.72,.36,.84),
        ("Concert Hall","diffuse",1.75,.022,6250,.09,1.18,.40,.86,.55,.75),
        ("Symphony Hall","diffuse",2.30,.027,5400,.105,1.30,.57,.90,.62,.84),
        ("Dark Hall","diffuse",1.90,.028,2250,.11,1.15,.27,.92,.26,.66),
        ("Bright Hall","diffuse",1.55,.019,11100,.078,1.08,.50,.79,.84,.70),
    ],
    "Room": [
        ("Small Room","diffuse",.32,.004,6500,.075,.58,.76,.37,.63,.38),
        ("Medium Room","diffuse",.57,.008,6000,.085,.76,.62,.52,.64,.49),
        ("Large Room","diffuse",.95,.014,5800,.093,.97,.53,.64,.60,.63),
        ("Studio Room","diffuse",.25,.003,4300,.065,.55,.43,.67,.48,.35),
        ("Chamber","diffuse",.82,.012,9300,.105,.91,.70,.74,.78,.61),
        ("Wooden Room","diffuse",.64,.011,3400,.085,.82,.67,.42,.47,.54),
    ],
    "Large spaces": [
        ("Cathedral","diffuse",3.55,.045,4700,.13,1.5,.47,.90,.66,.86),
        ("Church","diffuse",2.65,.032,3980,.115,1.30,.49,.84,.54,.76),
        ("Arena","diffuse",3.1,.063,6300,.14,1.53,.68,.69,.72,.93),
        ("Warehouse","diffuse",2.14,.038,7500,.13,1.28,.72,.46,.78,.82),
        ("Cave","modal",2.9,.051,2850,.125,1.4,.60,.42,.33,.68),
        ("Tunnel","modal",1.96,.060,4650,.12,1.41,.78,.26,.63,.44),
    ],
    "Classic and creative": [
        ("Plate","plate",1.65,.007,9400,.09,.94,.17,.90,.82,.84),
        ("Spring","spring",1.08,.012,6300,.105,.77,.47,.48,.62,.49),
        ("Ambient","diffuse",3.6,.035,3950,.15,1.50,.05,.99,.39,.92),
        ("Gated Reverb","gate",.56,.015,7500,.14,1.08,.45,.80,.88,.83),
        ("Reverse Reverb","reverse",.72,.012,4900,.14,1.10,.12,.88,.58,.88),
    ],
}.items():
    for definition in definitions:
        add(category, *definition)
add("Other","Dry / No Reverb","dry",1.25,0,4200,0,1,.36,.72,.42,.58)
add("Other","Custom Reverb","diffuse",1.25,.016,4200,.09,1,.36,.72,.42,.58)
PRESETS["Shimmer"] = dict(category="Classic and creative", supported=False,
                          reason="Octave-shifted feedback is not implemented.")


def validate(raw):
    if raw is None:
        return None
    if not isinstance(raw, dict) or raw.get("preset") not in PRESETS:
        raise ValueError("Choose a reverb preset.")
    preset = PRESETS[raw["preset"]]
    if not preset["supported"]:
        raise ValueError(preset["reason"])
    template = preset["settings"]
    if template is None:
        return None
    if set(raw)-set(template):
        raise ValueError("Unknown reverb control.")
    result = {**template, **raw, "model": template["model"]}
    for key,(lo,hi,_) in LIMITS.items():
        v=float(result[key])
        if not isfinite(v) or not lo<=v<=hi:
            raise ValueError(f"{key} must be between {lo} and {hi}.")
        result[key]=v
    if result["curve"] not in {"cosine","smoothstep","linear"}:
        raise ValueError("Unknown transition curve.")
    if result["ir"] is not None:
        import re
        if not isinstance(result["ir"], str) or not re.fullmatch("[0-9a-f]{32}", result["ir"]):
            raise ValueError("Invalid impulse response reference.")
    return result


def convolve_band(field, cutoff):
    x=np.arange(-96,97)
    kernel=np.sinc(2*cutoff/SR*x)*np.hanning(len(x))
    kernel/=np.sum(kernel)
    return np.column_stack([np.convolve(ch,kernel,mode="full")[96:96+len(ch)] for ch in field.T])


def custom_ir(path):
    pcm = ffmpeg("-f", "wav", "-i", path, "-t", 4.01, "-ac", 2, "-ar", SR,
                 "-f", "f32le", "-", capture=True)
    data=np.frombuffer(pcm,"<f4").reshape(-1,2).astype(float)
    if not 48<=len(data)<=4*SR or not np.isfinite(data).all() or np.max(np.abs(data))<1e-6:
        raise ValueError("Impulse must contain a finite, non-silent response of at most four seconds.")
    return data


def impulse(config, path=None):
    c=config
    if c["model"]=="dry":
        return np.array([[10**(c["gain"]/20)]*2])
    v5 = dict(zip(("Soft Hall","Large Warm Hall","Dreamy Hall"),HALLS.values()))
    if c["model"]=="v5" and not path:
        original=v5[c["preset"]]
        base=PRESETS[c["preset"]]["settings"]
        acoustic_keys=set(LIMITS)-{"attack","release","persistence"}
        if all(c[key]==base[key] for key in acoustic_keys):
            return v5_impulse(original)
    decay=min(4.5,c["decay"]*c["size"]**.38)
    predelay=round(c["predelay"]*SR)
    count=round(SR*decay)
    t=np.arange(count)/SR
    rng=np.random.default_rng(7855)
    width=c["width"]
    noise=np.sqrt(1-width)*rng.standard_normal((count,1))+np.sqrt(width)*rng.standard_normal((count,2))
    if path:
        wet=custom_ir(path)
        # Stretch/compress the measured tail without time-stretching the song.
        at=np.arange(min(4*SR,round(len(wet)*c["size"])))/c["size"]
        wet=np.column_stack([np.interp(at,np.arange(len(wet)),ch,right=0) for ch in wet.T])
        t=np.arange(len(wet))/SR
        mono=wet.mean(axis=1,keepdims=True)
        field=mono+(wet-mono)*width
    elif c["model"] in {"plate","spring","modal"}:
        # Diffuse field plus dispersive modes; spring chirps, plate modes cluster.
        modes=np.zeros_like(noise)
        base={"plate":410,"spring":135,"modal":82}[c["model"]]/c["size"]
        for n in range(1,25):
            frequency=base*n**(1.24 if c["model"]=="plate" else 1.09)
            phase=2*np.pi*(frequency*t+(frequency*.12 if c["model"]=="spring" else 0)*t*t)
            modes+=np.sin(phase[:,None]+rng.uniform(0,2*np.pi,2))*np.exp(-t[:,None]*(2+n*.27))/np.sqrt(n)
        field=noise*.76+modes*.24
    else:
        field=noise
    slow=convolve_band(field,min(900,c["high_cut"]*.6))
    fast=convolve_band(field,c["high_cut"])-slow
    bass=convolve_band(field,240)
    hz_decay=np.exp(-np.log(1000)*t/(decay*c["hf_damp"]))
    lf_decay=np.exp(-np.log(1000)*t/(decay*c["lf_damp"]))
    mid_decay=np.exp(-np.log(1000)*t/decay)
    if c["model"] in {"gate","reverse"} and not path:
        x=t/decay
        shape=np.minimum(x/.03,1)*np.minimum((1-x)/.065,1) if c["model"]=="gate" else x**1.7*np.minimum((1-x)/.045,1)
        slow, fast, bass=(band*shape[:,None] for band in (slow,fast,bass))
        lf_decay=mid_decay=np.ones_like(t)
        hz_decay=np.exp(-2*t*(1-c["hf_damp"]))
    build=.010+.085*c["diffusion"]*c["size"]
    tap_centers=np.array([.012,.031,.061])*c["size"]
    reflection=sum(np.exp(-.5*((t-center)/(.003+.014*c["diffusion"]))**2) for center in tap_centers)
    entry=np.sin(np.pi/2*np.minimum(t/build,1))**2+c["early"]*.4*reflection
    wet=((slow-bass)*mid_decay[:,None]+.62*fast*hz_decay[:,None]+bass*lf_decay[:,None])*entry[:,None]
    wet-=convolve_band(wet,c["low_cut"])
    wet*=np.minimum(1,(len(t)-1-np.arange(len(t)))/(.018*SR))[:,None]
    peak_energy=np.maximum(np.linalg.norm(wet,axis=0),1e-9)
    wet*=min(c["mix"]*c["intensity"],.26)/peak_energy
    dry=10**(c["gain"]/20)*(1-.22*c["mix"])
    result=np.vstack((np.zeros((max(1,predelay),2)),wet*10**(c["gain"]/20)))
    result[0]=dry
    return result


def render_ir(config, output, uploaded=None):
    raw=impulse(config, uploaded)
    # Prevent PCM coefficient clipping: scale only this revealed branch.
    peak=np.max(np.abs(raw))
    if peak>=1.999:
        raw*=1.999/peak
    # Float WAV can represent direct gains above unity without saturating coefficients.
    if np.max(np.abs(raw))>1:
        import subprocess
        subprocess.run(["ffmpeg","-nostdin","-v","error","-n","-f","f32le","-ar",str(SR),"-ac","2",
                        "-i","pipe:0","-c:a","pcm_f32le",str(output)],
                       input=raw.astype("<f4").tobytes(),check=True)
    else:
        write_ir(output,raw)
    energy=np.cumsum(np.sum(raw[::-1]**2,axis=1))[::-1]
    return [[round(i/SR,4),round(float(10*np.log10(max(energy[i]/max(energy[0],1e-12),1e-8))),2)]
            for i in np.unique(np.linspace(0,len(raw)-1,96).astype(int))]
