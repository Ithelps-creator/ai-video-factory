"""Local acoustic processing on the original 48 kHz source clock."""
import json
import subprocess
from pathlib import Path
import wave
from tempfile import TemporaryDirectory

import numpy as np

SR = 48000
PROFILES = {
    "Approved Smooth Hall": dict(low=280, high=550, trapped=.55, transition=.65, hall=1, volume=1),
    "Cleaner Enclosure": dict(low=340, high=680, trapped=.55, transition=.65, hall=1, volume=1),
    "Diffuse Hall (Review)": dict(low=340, high=680, trapped=.55, transition=.65, hall=1, volume=1,
                                  hall_model="diffuse"),
    "Strongly Muffled": dict(low=195, high=400, trapped=.48, transition=.65, hall=1, volume=1),
    "Subtle Reveal": dict(low=650, high=1300, trapped=.74, transition=.65, hall=.55, volume=1),
}
PROFILES["Custom"] = dict(PROFILES["Approved Smooth Hall"])
LIMITS = dict(low=(100, 4000), high=(150, 8000), trapped=(.1, 1),
              transition=(.1, 2), attack=(.014, .25), release=(.025, .40), hall=(0, 1.3), volume=(.05, 1.5))


def ffmpeg(*args, capture=False):
    result = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "1",
                             "-filter_complex_threads", "1", "-protocol_whitelist", "file,pipe",
                             "-format_whitelist", "mp3,wav,mov", *map(str, args)],
                            stdout=subprocess.PIPE if capture else None, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip()[-1600:] or "FFmpeg failed.")
    return result.stdout


def probe(path):
    return json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                                              "-format_whitelist", "mp3,wav,mov", "-show_streams",
                                              "-show_format", "-of", "json", str(path)], timeout=15))


def audio_info(path):
    info = probe(path)
    stream = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if not stream:
        raise ValueError("Choose a file with an audio stream.")
    if stream["codec_name"] not in {"aac", "alac", "mp3"} and not stream["codec_name"].startswith("pcm_"):
        raise ValueError("Supported sources are MP3, WAV and M4A.")
    return dict(duration=float(info["format"]["duration"]), codec=stream["codec_name"],
                channels=stream["channels"], rate=int(stream["sample_rate"]))


def profile(name, changes):
    value = {"attack":.055, "release":.105, **PROFILES[name], **changes}
    model = value.pop("hall_model", "taps")
    if model not in {"taps", "diffuse"} or set(value) != set(LIMITS):
        raise ValueError("Unexpected acoustic control.")
    for key, (lo, hi) in LIMITS.items():
        val = float(value[key])
        if not lo <= val <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}.")
        value[key] = val
    if value["low"] >= value["high"]:
        raise ValueError("The second cutoff must be above the first.")
    return {**value, "hall_model": model}


def visible_escape(frames, fps):
    """Use the first output frame whose countdown and ring field are both clear."""
    for i in range(0, len(frames), 60//fps):
        if not frames[i][1]:
            return i/60
    return None


def aligned_offset(climax, reveal, start, end, duration):
    earliest = start+reveal
    latest = end-duration+reveal
    if latest < earliest:
        raise ValueError(f"The selected segment needs {duration:.3f}s. Extend it or choose another seed.")
    if climax is None or not earliest-.000001 <= climax <= latest+.000001:
        raise ValueError(f"For this seed and segment, choose a song climax between {earliest:.3f}s and {latest:.3f}s, extend the segment or try another seed.")
    return max(start, climax-reveal)


def diffuse_ir(path, intensity):
    clock = np.arange(round(.92*SR), dtype=np.float64)/SR
    noise = np.random.default_rng(733).standard_normal((len(clock), 2))
    # Smear the wet field with a low-pass impulse. Avoid four audible copies.
    taps = np.exp(-np.arange(32)/3.6)
    taps /= taps.sum()
    for channel in range(2):
        noise[:, channel] = np.convolve(noise[:, channel], taps, mode="full")[:len(clock)]
    tail = np.minimum(1, np.maximum(0, clock-.023)/.105)*np.exp(-7.5*clock)
    ir = noise*tail[:, None]
    ir *= (.092*intensity)/np.linalg.norm(ir, axis=0)
    for channel, reflections in enumerate((((.018,.045),(.031,-.030),(.047,.024)),
                                            ((.021,.041),(.037,.027),(.052,-.021)))):
        for at, gain in reflections:
            ir[round(at*SR), channel] += intensity*gain
    # Direct sound stays at unity. A 32-bit IR keeps quantization below the tail.
    ir[0] = 1
    with wave.open(str(path), "wb") as stream:
        stream.setparams((2, 4, SR, 0, "NONE", ""))
        stream.writeframes(np.round(ir*2147483647).astype("<i4").tobytes())


def process(source, out, *, offset, duration, escape=None, settings=None, mode="transition", effects=None,
            effect_volume=0, blend=None, hall_ir=None):
    p = settings or PROFILES["Approved Smooth Hall"]
    count = round(duration*SR)
    source_duration = audio_info(source)["duration"]
    if not 0 <= offset <= source_duration or count <= 0:
        raise ValueError("Invalid source start or duration.")
    offset = round(offset*SR)/SR
    at = None if escape is None else round(escape*SR)
    fade = round(p["transition"]*SR)
    if mode == "transition" and at is not None and not 0 <= at <= count-fade:
        raise ValueError("The video must include the full transition after escape.")
    low = f"lowpass=f={p['low']}:p=2:precision=f64,lowpass=f={p['high']}:p=2:precision=f64,volume={p['trapped']}"
    reflection = "|".join(str(x*p["hall"]) for x in (.35,.25,.15,.08))
    hall = f"aecho=0.8:0.85:45|90|160|250:{reflection}" if p["hall"] else "anull"
    diffuse = p.get("hall_model") == "diffuse" and p["hall"] and (
        mode == "revealed" or mode == "transition" and (at is not None or blend is not None))
    with TemporaryDirectory() as directory:
        extra = []
        graph = f"[0:a]aresample={SR},aformat=channel_layouts=stereo,atrim=end_sample={count},asetpts=PTS-STARTPTS"
        hall_input = ""
        if diffuse:
            ir = hall_ir
            if ir is None:
                ir = Path(directory)/"hall.wav"
                diffuse_ir(ir, p["hall"])
            extra.extend(["-i", ir])
            hall_input = "[1:a]"
            hall = "afir=dry=1:wet=1:gtype=none:irnorm=-1:precision=double:minp=256:maxp=1024"
        if blend is not None:
            if mode != "transition" or len(blend) != count or not np.isfinite(blend).all() or np.any((blend<0)|(blend>1)):
                raise ValueError("Invalid continuous acoustic envelope.")
            weights = Path(directory)/"weights.wav"
            pcm = np.stack((1-blend, blend), axis=1)
            with wave.open(str(weights), "wb") as stream:
                stream.setparams((2, 4, SR, 0, "NONE", ""))
                stream.writeframes(np.round(pcm.astype(np.float64)*2147483647).astype("<i4").tobytes())
            index = 1+len(extra)//2
            extra.extend(["-i", weights])
            graph += (f",asplit=2[a][b];[a]{low}[inside];[b]{hall_input}{hall}[outside];"
                      f"[{index}:a]channelsplit=channel_layout=stereo[left][right];"
                      "[left]pan=stereo|c0=c0|c1=c0[w0];[right]pan=stereo|c0=c0|c1=c0[w1];"
                      "[inside][w0]amultiply[m0];[outside][w1]amultiply[m1];"
                      "[m0][m1]amix=inputs=2:duration=shortest:normalize=0")
        elif mode == "transition" and at is not None:
            graph += (f",asplit=2[a][b];[a]{low},atrim=end_sample={at+fade}[x];"
                      f"[b]{hall_input}{hall},atrim=start_sample={at}:end_sample={count},asetpts=PTS-STARTPTS[y];"
                      f"[x][y]acrossfade=ns={fade}:c1=qsin:c2=qsin")
        elif mode in {"transition", "muffled"}:
            graph += ","+low
        elif mode == "revealed":
            graph += f"[dry];[dry]{hall_input}{hall}" if diffuse else ","+hall
        elif mode != "original":
            raise ValueError("Unknown audio preview mode.")
        graph += f",volume={p['volume']}"
        if effects and effect_volume:
            effect_index = 1+len(extra)//2
            extra.extend(["-i", effects])
            graph += (f"[music];[{effect_index}:a]volume={effect_volume}[effects];"
                      "[music][effects]amix=inputs=2:duration=first:normalize=0")
        render_graph(source, out, offset, source_duration, count, graph, extra)
    return dict(start_sample=at, end_sample=None if at is None else at+fade, rate=SR,
                samples=count, source_start_sample=round(offset*SR))


def render_graph(source, out, offset, source_duration, count, graph, extra):
    edge = min(round(.04*SR), count//4)
    graph += (f",alimiter=limit=.85:level=0:latency=1,afade=ss=0:ns={edge},"
              f"afade=t=out:ss={count-edge}:ns={edge},atrim=end_sample={count}[out]")
    # Validate the selected source independently so echo tails cannot conceal a short input.
    if offset+count/SR > source_duration+.001:
        raise ValueError(f"Music needs {count/SR:.3f}s after its start.")
    ffmpeg("-n", "-xerror", "-ss", f"{offset:.9f}", "-i", source, *extra, "-filter_complex", graph,
           "-map", "[out]", "-c:a", "pcm_s24le", out)
    with wave.open(str(out), "rb") as stream:
        if stream.getnframes() != count:
            raise ValueError("The source decoded fewer samples than the selected duration.")


def mux(visual, soundtrack, output):
    ffmpeg("-n", "-i", visual, "-i", soundtrack, "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", output)


def verify(output, duration):
    info = probe(output)
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    if (audio["channels"] != 2 or int(audio["sample_rate"]) != SR
            or abs(float(audio["duration"])-duration) > .025
            or abs(float(video["duration"])-duration) > .025):
        raise ValueError("Encoded audio and video do not match the target timeline.")
    ffmpeg("-xerror", "-i", output, "-f", "null", "-")
    return info


def video_digest(path):
    return ffmpeg("-i", path, "-map", "0:v:0", "-c", "copy", "-f", "hash", "-", capture=True).decode().strip()
