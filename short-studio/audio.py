"""Generate timed local narration and the original stereo sound bed."""
import argparse
import difflib
from itertools import groupby
import json
import os
from pathlib import Path
import re
import sys
import time
import wave

import numpy as np

ROOT = Path(__file__).resolve().parent
MODELS = ROOT.parent / "blackhole-short/models"
RATE = 24000


def align_words(voice, text, timings):
    words = text.split()
    groups = [list(g) for space, g in groupby(timings, key=lambda t: t.phoneme.isspace())
              if not space]
    if len(groups) == len(words):
        return [(w, g[0].start, g[-1].end) for w, g in zip(words, groups, strict=True)]
    # Some pronunciations merge neighboring function words, such as "of a".
    tokens = [[t for t in group] for group in groups]
    native = [t for group in tokens for t in group]
    reference = [voice.tokenizer.known(voice.tokenizer.phonemize(w)).replace(" ", "")
                 for w in words]
    text_phonemes = "".join(reference)
    matcher = difflib.SequenceMatcher(None, text_phonemes, "".join(t.phoneme for t in native),
                                      autojunk=False)
    if matcher.ratio() < .72:
        raise ValueError(f"Unreliable phoneme alignment for: {text}")
    boundaries = {0: 0, len(text_phonemes): len(native)}
    for i, j, n in matcher.get_matching_blocks():
        for k in range(n + 1):
            if 0 < i+k < len(text_phonemes):
                boundaries[i+k] = j+k
    known = sorted(boundaries)
    offsets = np.cumsum([0, *(len(p) for p in reference)])
    mapped = np.interp(offsets, known, [boundaries[k] for k in known]).round().astype(int)
    return [(w, native[min(a, len(native)-1)].start, native[max(a, b-1)].end)
            for w, a, b in zip(words, mapped[:-1], mapped[1:], strict=True)]


def synthesize(voice, episode, direction=None):
    from factory.emotion import kokoro_spoken_text

    shots = episode["shots"]
    edges = [*episode["chapters"], len(shots)]
    chapters = [shots[start:end] for start, end in zip(edges[:-1], edges[1:], strict=True)]
    delivery = [(1, .11)] * len(chapters)
    if direction:
        rate = {"measured": .96, "conversational": 1, "brisk": 1.04}
        pause = {"flow": .11, "breath": .16, "beat": .22}
        beats = direction["beats"]
        delivery = [
            (sum(rate[b["pace"]] for b in beats[start:end]) / (end - start),
             sum(pause[b["pause"]] for b in beats[start:end]) / (end - start))
            for start, end in zip(edges[:-1], edges[1:], strict=True)
        ]
    speech_start, gap = .09, .20
    speed = 1.0
    adaptive = episode.get("adaptiveDuration", False)
    best = None
    target = episode["duration"] - .70
    for _ in range(3 if adaptive else 7):
        takes = []
        for chapter, (pace, pause) in zip(chapters, delivery, strict=True):
            text = " ".join(shot["line"] for shot in chapter)
            spoken = kokoro_spoken_text(text)
            audio, rate, timings = voice.create_timed(
                spoken, episode["voice"], speed=speed*pace, lang=episode.get("language", "en-us"),
                sentence_pause=pause, clause_pause=.04,
                continuous=True,
            )
            if rate != RATE or not timings:
                raise ValueError("Kokoro export must supply native phoneme durations at 24 kHz")
            words = [(word, start, end) for word, (_, start, end) in
                     zip(text.split(), align_words(voice, spoken, timings), strict=True)]
            # Drop synthesis tails beyond the last audible word and preserve phoneme offsets.
            audio = audio[:round((words[-1][2]+.06)*RATE)].copy()
            edge_fade = min(round(.016*RATE), len(audio)//2)
            audio[-edge_fade:] *= np.linspace(1, 0, edge_fade)
            takes.append((chapter, audio, words))
        predicted = sum(len(audio) for _, audio, _ in takes)/RATE + speech_start + gap*(len(takes)-1)
        if best is None or abs(predicted-target)<abs(best[0]-target):
            best = (predicted, speed, takes)
        if abs(predicted-target) < .55 and predicted < episode["duration"]-.18:
            break
        speed = float(np.clip(speed*predicted/target, .7, 1.35))
    else:
        if adaptive:
            predicted, speed, takes = best
            episode["duration"] = round(predicted + .70, 3)
            print(f"Adjusted edit to the natural speech length: {episode['duration']:.2f}s", flush=True)
        elif predicted > episode["duration"]-.15 or predicted < episode["duration"]-2:
            raise RuntimeError(f"Script does not fit the timeline naturally ({predicted:.2f}s)")
    print(f"Kokoro speech {predicted:.2f}s at {speed:.3f} speed, "
          f"{sum(len(timed) for _, _, timed in takes)} timed words", flush=True)
    return assemble(episode, takes, speech_start, gap)


def assemble(episode, takes, speech_start=.09, gap=0):
    speech = np.zeros(round(episode["duration"] * RATE), dtype=np.float32)
    cue_shots = []
    cursor = round(speech_start*RATE)
    for chapter, audio, timed_words in takes:
        speech[cursor:cursor+len(audio)] = audio
        i = 0
        for shot in chapter:
            count = len(shot["line"].split())
            emphatic = {word for phrase in shot.get("emphasis", [])
                        for word in re.findall(r"[\w']+", phrase.casefold())}
            words = [
                {"text": word, "startMs": round((cursor/RATE+start)*1000),
                 "endMs": round((cursor/RATE+end)*1000),
                 "emphasis": re.sub(r"[^\w']", "", word.casefold()) in emphatic}
                for word, start, end in timed_words[i:i+count]
            ]
            cue_shots.append({**shot, "startMs": max(0, words[0]["startMs"]-85), "words": words})
            i += count
        assert i == len(timed_words)
        cursor += len(audio) + round(gap*RATE)
    cue_shots[0]["startMs"] = 0
    for current, following in zip(cue_shots, cue_shots[1:]):
        current["endMs"] = following["startMs"]
    cue_shots[-1]["endMs"] = round(episode["duration"]*1000)
    return speech, cue_shots


def score(speech, shots, episode):
    """An original synth score, with restrained, separately cued sound design."""
    time = np.arange(len(speech), dtype=np.float32)/RATE
    duration = episode["duration"]
    music = np.zeros((len(time), 2), dtype=np.float32)
    chords = [(55, 82.41, 130.81), (43.65, 65.41, 110), (49, 73.42, 116.54), (41.2, 61.74, 98)]
    span = duration/len(chords)
    for i, chord in enumerate(chords):
        window = np.clip((time-i*span+2)/3, 0, 1)*np.clip(((i+1)*span+2-time)/3, 0, 1)
        for j, hz in enumerate(chord):
            phase = 2*np.pi*hz*time
            for side in range(2):
                motion = 0.44*np.sin(2*np.pi*(.17+.03*j)*time+side*.9)
                music[:, side] += window*(.014/(1+j*.22))*np.sin(phase+motion+i+j)
    pulse = np.mod(time, .90)
    music += (.013*np.exp(-pulse*10)*(1-np.exp(-pulse*75))*np.sin(2*np.pi*47*pulse))[:,None]
    music *= (np.clip(time/.35,0,1)*np.clip((duration-time)/1.7,0,1))[:,None]
    for cue in episode.get("soundCues", []):
        at = shots[cue["shot"]]["startMs"]/1000
        dt = time-at
        pos = np.maximum(dt, 0)
        if cue["type"] == "impact":
            sound = .07*np.exp(-pos*4)*(1-np.exp(-pos*95))*np.sin(2*np.pi*(58*pos-5*pos**2))
            music += (sound*(dt>=0))[:,None]
        elif cue["type"] == "signal":
            music += (.017*(dt>=0)*np.exp(-pos*3)*(1-np.exp(-pos*60))
                      *np.sin(2*np.pi*(410*pos-40*pos**2)))[:,None]
        elif cue["type"] == "hush":
            music *= (1-.72*np.exp(-((dt-.16)/.75)**2))[:,None]
        else:
            swell = np.exp(-((dt+.15)/.32)**2)
            for side in range(2):
                music[:,side] += .021*swell*np.sin(2*np.pi*(69*dt+29*dt**2)+side*.6)
    speech = speech * (.83/max(.001, np.max(np.abs(speech))))
    if episode.get("voicePriorityMix"):
        # Cue windows anticipate syllables, retain a short release and include effects.
        active=np.zeros(len(time),dtype=bool)
        envelope=np.ones(len(time),dtype=np.float32)
        for shot in shots:
            for word in shot["words"]:
                start=round(word["startMs"]*RATE/1000)
                end=round(word["endMs"]*RATE/1000)
                active[start:end]=True
                left=max(0,start-round(.08*RATE))
                right=min(len(time),end+round(.18*RATE))
                influence=np.concatenate((np.linspace(1,.24,start-left,endpoint=False),
                    np.full(end-start,.24), np.linspace(.24,1,right-end,endpoint=False)))
                envelope[left:right]=np.minimum(envelope[left:right],influence)
        original=music.copy()
        music*=envelope[:,None]
        if active.any():
            rms=lambda x: float(np.sqrt(np.mean(np.square(x),dtype=np.float64)))
            gap=lambda bed: round(20*np.log10(max(rms(speech[active]),1e-8)/max(rms(bed[active]),1e-8)),2)
            levels={"activeSpeechToBedDbBefore":gap(original),"activeSpeechToBedDbAfter":gap(music),
                    "activeSpeechSamples":int(active.sum()),"minimumBedGain":float(envelope.min())}
            print("Voice priority metrics: "+json.dumps(levels),flush=True)
    return np.clip(music+speech[:,None], -.97, .97)


def verify(shots, duration):
    words = [word for shot in shots for word in shot["words"]]
    if any(not 0 <= w["startMs"] < w["endMs"] <= duration*1000 for w in words):
        raise ValueError("A caption falls outside the audio or has zero duration")
    if any(a["startMs"] >= b["startMs"] or a["endMs"] > b["startMs"]
           for a,b in zip(words, words[1:])):
        raise ValueError("Caption times overlap or run backward")


def kokoro(episode, direction=None):
    import onnxruntime as ort
    from kokoro_onnx import Kokoro

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(MODELS/"kokoro-v1.0.int8.onnx"),
                                   sess_options=options, providers=["CPUExecutionProvider"])
    voice = Kokoro.from_session(session, str(MODELS/"voices-v1.0.bin"))
    return synthesize(voice, episode, direction)


def kokoro_stage(input_path, output_path):
    request = json.loads(input_path.read_text())
    episode = request["episode"]
    speech, shots = kokoro(episode, request["direction"])
    np.savez(output_path, speech=speech, shots=json.dumps(shots), duration=episode["duration"])
    print(f"Kokoro completed {len(speech)/RATE:.2f}s of timed audio", flush=True)


def write_mix(speech, timeline, output):
    mix = score(speech, timeline["shots"], timeline)
    with wave.open(str(output), "wb") as wav:
        wav.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
        wav.writeframes((mix*32767).astype("<i2").tobytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--reuse-narration", type=Path, nargs=4,
                        metavar=("REQUEST", "WAV", "METRICS", "TRANSCRIPT"))
    parser.add_argument("--kokoro-stage", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--mix-stage", type=Path, nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.mix_stage:
        source, output = args.mix_stage
        write_mix(np.load(source, allow_pickle=False), json.loads(args.episode.read_text()), output)
        return
    if args.reuse_narration and not args.output_dir:
        parser.error("--reuse-narration requires a separate --output-dir")
    if args.kokoro_stage:
        kokoro_stage(args.episode, args.kokoro_stage)
        return
    episode = json.loads(args.episode.read_text())
    public = args.output_dir or ROOT.parent/"remotion-project/public"/episode["slug"]
    public.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    report = {"fallbacks": []}
    take = None
    work_dir = args.episode.resolve().parent
    if args.reuse_narration:
        from factory.narration import replay
        take = replay(episode, report, args.reuse_narration)
    else:
        from factory.narration import cache_dir, save_json, synthesize as synthesize_directed
        from factory.narration_guard import StageRunner
        folder = cache_dir(episode, work_dir)
        runner = StageRunner(folder)
        if "narrationPlaybackSpeed" in episode:
            take = synthesize_directed(episode, report, work_dir, runner)
    direction = report.get("direction")
    if direction:
        episode["shots"] = [
            {**shot, "emphasis": [beat["emphasis"]]} if beat["emphasis"] else shot
            for shot, beat in zip(episode["shots"], direction["beats"], strict=True)
        ]
    if take is None:
        request = folder / "kokoro-request.json"
        output = folder / "kokoro-pending.npz"
        save_json(request, {"episode": episode, "direction": direction})
        runner.run("kokoro", [sys.executable, "-u", __file__, request,
                                          "--kokoro-stage", output], 360)
        with np.load(output, allow_pickle=False) as saved:
            speech = saved["speech"]
            shots = json.loads(saved["shots"].item())
            episode["duration"] = saved["duration"].item()
        output.unlink()
        report.update(engine="kokoro", model="kokoro-v1.0.int8", voice=episode["voice"],
                      alignment="native phoneme timings")
    else:
        speech, shots = assemble(episode, [(episode["shots"], *take)])
    verify(shots, episode["duration"])
    pending_mix = public/f".mix-{os.getpid()}.wav"
    timeline = {**episode, "shots": shots, "narration": report}
    target = (public if args.reuse_narration else args.episode.parent)/"timeline.json"
    temporary = target.with_suffix(f".{os.getpid()}.tmp")
    if args.reuse_narration:
        write_mix(speech, timeline, pending_mix)
    else:
        speech_path = folder/f"mix-input-{os.getpid()}.npy"
        temporary.write_text(json.dumps(timeline))
        np.save(speech_path, speech, allow_pickle=False)
        try:
            runner.run("mix", [sys.executable, "-u", __file__, temporary,
                               "--mix-stage", speech_path, pending_mix], 45)
        finally:
            speech_path.unlink(missing_ok=True)
    report["stageSeconds"] = round(time.monotonic() - started, 2)
    temporary.write_text(json.dumps(timeline, indent=2)+"\n")
    pending_mix.replace(public/"mix.wav")
    temporary.replace(target)
    print(f"Narration engine: {report['engine']}", flush=True)
    print("Shot starts:", ", ".join(f"{s['id']} {s['startMs']/1000:.2f}s" for s in shots))


if __name__ == "__main__":
    main()
