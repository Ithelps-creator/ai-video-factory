"""V5 listening candidates. Reuse the V4 video, trapped branch and blend."""
import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import wave

import numpy as np

from .audio import SR, ffmpeg, mux, process, profile, verify, video_digest
from .audit_audio import aligned, loudness, samples


@dataclass(frozen=True)
class Hall:
    predelay: float
    buildup: float
    rt60: float
    upper_rt60: float
    ceiling_hz: float
    wet_energy: float
    shared_field: float


HALLS = {
    "A-soft-hall": Hall(.016, .068, 1.25, .53, 4200, .076, .42),
    "B-large-warm-hall": Hall(.024, .105, 2.05, .70, 3000, .090, .29),
    "C-dreamy-hall": Hall(.030, .142, 2.50, .90, 3600, .112, .16),
}


def lowpass(cutoff):
    # Short, normalized FIR kernels for shaping the reverberant field only.
    locations = np.arange(-160, 161)
    kernel = np.sinc(2*cutoff/SR*locations)*np.hanning(len(locations))
    return kernel/kernel.sum()


def impulse(hall):
    count = round((hall.predelay+1.08*hall.rt60)*SR)
    t = np.maximum(0, np.arange(count)/SR-hall.predelay)
    # Diffuse onset and no isolated taps. The stereo fields share energy
    # without either channel receiving a delayed copy of the other.
    rng = np.random.default_rng(20261211)
    shared = rng.standard_normal((count, 1))
    field = np.sqrt(hall.shared_field)*shared + np.sqrt(1-hall.shared_field)*rng.standard_normal((count, 2))
    def filtered(cutoff):
        return np.column_stack([np.convolve(channel, lowpass(cutoff), mode="same")
                                for channel in field.T])
    low = filtered(900)
    upper = filtered(hall.ceiling_hz)-low
    attack = np.sin(np.pi/2*np.minimum(1, t/hall.buildup))**2
    fade = np.minimum(1, (count-1-np.arange(count))/(.05*SR))
    # RT60 is defined on amplitude. High-frequency energy decays faster.
    ir = (low*np.exp(-np.log(1000)*t/hall.rt60)[:, None]
          + .52*upper*np.exp(-np.log(1000)*t/hall.upper_rt60)[:, None])
    ir *= (attack*fade)[:, None]
    ir *= hall.wet_energy/np.linalg.norm(ir, axis=0)
    ir[0] = 1.
    return ir


def write_ir(path, ir):
    with wave.open(str(path), "wb") as stream:
        stream.setparams((2, 4, SR, 0, "NONE", ""))
        stream.writeframes(np.round(ir*2147483647).astype("<i4").tobytes())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("v4", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    meta = json.loads((args.v4/"timeline.json").read_text())
    with np.load(args.v4/"timeline-data.npz") as data:
        envelope = data["blend"]
        clip_start = round(float(data["start"])*SR)
        if int(data["sample_rate"]) != SR:
            raise ValueError("The saved V4 envelope has an unexpected sample rate.")
    duration = len(envelope)/SR
    offset = (meta["source_start_sample"]-clip_start)/SR
    if abs(duration-meta["seconds"]) > 1/SR:
        raise ValueError("The saved envelope and video lengths disagree.")
    # Preserve the original DSP history before the excerpt. Only the saved
    # envelope is used in the actual review interval.
    gain = np.zeros(clip_start+len(envelope), dtype=np.float32)
    gain[clip_start:] = envelope
    visual = args.v4/"V14-continuous-acoustics.mp4"
    old_pcm = samples(args.v4/"V14-continuous-acoustics.wav")[:len(envelope)]
    trapped = envelope == 0
    approved = profile("Diffuse Hall (Review)", {})
    packet_hash = video_digest(visual)
    args.output.mkdir(parents=True, exist_ok=False)
    report = dict(video_packets=packet_hash, seconds=duration,
                  envelope_sha256=hashlib.sha256(envelope.tobytes()).hexdigest(),
                  source_start_sample=meta["source_start_sample"],
                  crossings=meta["crossings"], candidates={})
    with TemporaryDirectory(dir=args.output) as d:
        work = Path(d)
        for name, hall in HALLS.items():
            ir_path = work/"hall.wav"
            ir = impulse(hall)
            write_ir(ir_path, ir)
            full = work/f"{name}.wav"
            process(args.source, full, offset=offset, duration=len(gain)/SR,
                    settings=approved, blend=gain, hall_ir=ir_path)
            pcm = args.output/f"{name}.wav"
            ffmpeg("-n", "-i", full, "-af", f"atrim=start_sample={clip_start},asetpts=PTS-STARTPTS",
                   "-c:a", "pcm_s24le", pcm)
            current = samples(pcm)
            if len(current) != len(envelope) or not np.array_equal(current[trapped], old_pcm[trapped]):
                raise ValueError(f"{name}: settled muffled PCM differs from approved V4.")
            video = args.output/f"{name}.mp4"
            mux(visual, pcm, video)
            verify(video, duration)
            if video_digest(video) != packet_hash:
                raise ValueError("Copied video packets differ from V4.")
            encoded = samples(video)
            measurement = loudness(video)
            if measurement["dbtp"] >= 0:
                raise ValueError(f"{name}: encoded true peak exceeds the ceiling.")
            report["candidates"][name] = dict(
                hall=asdict(hall), trapped_samples_exact=int(trapped.sum()),
                alignment=aligned(encoded, current, slice(SR, 5*SR)), **measurement)
            print(video, flush=True)
    (args.output/"verification.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
