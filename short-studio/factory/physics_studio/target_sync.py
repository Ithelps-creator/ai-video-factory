"""Resumable inverse search over static V14 launch and ring layout parameters."""
from collections import Counter
from math import cos, log1p, sin
import time

import numpy as np

from .engines import FIELDS, World
from .acoustic_state import observe
from .music_sync import accepts, best_offset, event_clock
from .sections import transitions

VERSION = "target-2"


def compare(project, targets, events, duration, usable, offset):
    desired = [(m["time"]-offset, m["kind"] == "outward") for m in transitions(project)]
    actual = [(e["time"], e["kind"] != "inward") for e in events
              if e["kind"] in {"outward", "inward", "final"} and e.get("enclosure", True)]
    clock = sorted({0., duration, min(usable,duration),
                    *(t for t,_ in desired+actual if 0 <= t <= duration)})
    desired_changes, actual_changes = dict(desired), dict(actual)
    wanted = outside = False
    wrong = 0.
    lanes = []
    longest_open = longest_closed = run = 0.
    previous = None
    for start,end in zip(clock,clock[1:]):
        wanted = desired_changes.get(start,wanted)
        outside = actual_changes.get(start,outside)
        state = outside if start < usable else None
        run = run+end-start if state == previous else end-start
        previous = state
        if state is True:
            longest_open = max(longest_open,run)
        elif state is False:
            longest_closed = max(longest_closed,run)
        if wanted != state:
            wrong += end-start
        lanes.append(dict(start=start,end=end,requested=wanted,actual=state))
    result = best_offset(targets,[e for e in events if e["time"] <= min(usable,duration)],offset,offset,project["fps"])
    matched = {m["video_time"] for m in result["markers"] if m["within_tolerance"]
               and m["kind"] in {"outward","inward","final"}}
    unexpected = [t for t,_ in actual if t <= duration and t not in matched]
    for row in result["markers"]:
        nearby = min((e for e in events if accepts(row,e)),key=lambda e:abs(e["time"]+offset-row["time"]),default=None)
        if nearby:
            row["nearest"] = {**nearby,"error_ms":round(1000*(nearby["time"]+offset-row["time"]),3)}
    result.update(state_agreement=1-wrong/duration, unexpected=unexpected, lanes=lanes,
                  longest_spacious=longest_open,longest_muffled=longest_closed)
    return result


def search(project, engine, targets, asset_end, budget, cache, progress, check_cancel):
    from .storage import DATA, digest, physical, read, write
    origin = project["start"]
    horizon = min(asset_end,project["end"])-origin
    fps = project["fps"]
    # Floor the video duration to keep the chosen source endpoint inside the selection.
    target_frames = int(horizon*fps+1e-7)
    initial = project["physics"]
    base = engine.settings(initial,{})
    key = digest([VERSION,engine.version,project.get("id"),project.get("asset"),origin,horizon,
                  targets,physical(base),project["tail"],fps,project["seed_locked"]])
    journal = DATA/"target-search"/(key+".json")
    try:
        history = read(journal)
    except (OSError,ValueError):
        history = dict(tried={}, valid={}, scouts={}, generation=0)
    started = time.monotonic()
    count = 0
    bank = DATA/"music-trajectories"
    bank.mkdir(parents=True,exist_ok=True)

    def approach(events, objectives):
        # Give the optimizer a gradient of usefulness outside the reporting
        # tolerance. Ordered fit remains independently authoritative.
        return sum(t["priority"]*min(9,log1p(min(
            (abs(e["time"]+origin-t["time"])/t["tolerance"] for e in events if accepts(t,e)),
            default=1e4))) for t in objectives)/max(1,len(objectives))

    def rank(candidate):
        return candidate["objective"] + 1.5*approach(candidate["events"],targets)

    def diagnostic():
        return dict(generation=history["generation"], attempts=len(history["tried"]), new_attempts=count,
                    valid=len(history["valid"]), rejected=dict(Counter(reason for reason in history["tried"].values() if reason)),
                    seconds=round(time.monotonic()-started,3))

    def evaluate(options):
        nonlocal count
        check_cancel()
        try:
            cfg = engine.settings(options,{})
        except ValueError as error:
            ident = digest(["settings",options])
            if ident not in history["tried"]:
                count += 1
                history["tried"][ident] = "Invalid static parameters"
                history.setdefault("rejections",{})[ident] = dict(options=options,reason=str(error))
                write(journal,history)
                progress(count,budget)
            return
        ident = digest([engine.version,"canonical-clearance-1",physical(cfg),project["tail"],fps])
        if ident in history["tried"]:
            return
        count += 1
        try:
            path = bank/(ident+".json")
            try:
                data = read(path)
            except (OSError,ValueError):
                world, frames, metrics = engine.simulate(cfg,project["tail"],cache)
                visible = next(i for i,frame in enumerate(frames) if frame[1] == 0)/60
                length = (len(frames)//(60//fps))/fps
                data = dict(visible=visible, duration=length, metrics=metrics,
                            events=event_clock(type(world),cfg,length,frames,fps))
                write(path,data)
            length = data["duration"]
            # Ending hold is static scene configuration. There is no change
            # to the trapped trajectory or to the source song.
            tail = project["tail"]
            desired_tail = target_frames/fps - data["visible"]
            ready = .75 <= desired_tail <= 12 and target_frames/fps <= 85
            if ready:
                tail = desired_tail
                length = (round(data["visible"]*60)+round(60*tail))//(60//fps)/fps
                ready = abs(horizon-length) <= 1/fps+1e-7
            score = compare(project,targets,data["events"],horizon,length,origin)
            tolerance = score["within_tolerance"]
            # Missing events, continuity and whole-track agreement guide search.
            objective = (score["score"]/max(1,len(targets)) + 10*(1-score["state_agreement"])
                         + .07*len(score["unexpected"]) + min(1,abs(horizon-length)/20)
                         + min(.3,data["metrics"]["reference_count_mae"]/10000))
            exact = (ready and tolerance == len(targets) and score["state_agreement"] >= .95
                     and not score["unexpected"])
            history["valid"][ident] = dict(**score,objective=objective, physics=options, seed=cfg.seed,
                events=data["events"], duration=length, duration_error=horizon-length, ending_hold=tail,
                export_ready=ready, exact=exact, final_escape=data["metrics"]["final_escape"],
                motion=data["metrics"],
                final_frame=next((e["frame_time"] for e in data["events"] if e["kind"]=="final"),None))
            history["tried"][ident] = None
        except (ValueError,RuntimeError,StopIteration) as error:
            # Keep detailed errors in the journal, with a bounded category in the summary.
            history["tried"][ident] = str(error).split(":")[0][:140] or type(error).__name__
            history.setdefault("rejections",{})[ident] = dict(options=options, reason=str(error))
            # Incomplete runs can still suggest a useful early collision sequence.
            # They never enter the verified candidate list or the export path.
            if str(error).startswith("Incomplete"):
                prefix = min(horizon,max(3,targets[min(1,len(targets)-1)]["time"]-origin+1))
                _,changes,_ = observe(cfg,prefix,World)
                events = [dict(kind="outward" if e.outside else "inward",time=e.time)
                          for e in changes if e.ring is not None]
                requested = [target for target in targets if target["time"]-origin<=prefix]
                if requested and events:
                    history["scouts"][ident] = dict(physics=options,score=approach(events,requested)+.08*len(events))
        write(journal,history)
        progress(count,budget)

    evaluate(initial)
    if history["generation"]==0 and count<budget:
        # Warm start from explicitly compatible, formerly validated trajectories.
        for path in sorted(bank.glob("*.json"),key=lambda path:path.stat().st_mtime,reverse=True)[:48]:
            try:
                old = read(path)
            except (OSError,ValueError):
                continue
            baseline = old.get("base")
            options = old.get("options")
            if (baseline == initial and isinstance(options,dict)
                    and (not project["seed_locked"] or options.get("seed",base.seed) == base.seed)):
                evaluate(options)
                if count>=min(5,budget):
                    break
    while count<budget and history["generation"]<8192:
        if any(c["exact"] for c in history["valid"].values()):
            break
        generation = history["generation"]+1
        history["generation"] = generation
        pool = sorted(history["valid"].values(),key=rank)
        # Alternate between better acoustic shapes, longer openings and broad
        # probes. Irrational strides stratify each independent parameter.
        parent = initial
        if pool and generation%4 in {1,2,3}:
            if generation%4==3:
                parent = max(pool,key=lambda c:c["longest_spacious"])["physics"]
            else:
                parent = pool[(generation//4)%min(5,len(pool))]["physics"]
        scouts = sorted(history["scouts"].values(),key=lambda scout:scout["score"])
        if scouts and generation%8==5:
            parent = scouts[(generation//8)%min(4,len(scouts))]["physics"]
        cfg = engine.settings(parent,{})
        _,_,vx,vy = cfg.balls[0]
        phase = (generation*np.sqrt([2.,3.,5.,7.,11.]) % 1)*2-1
        scale = (1.,.018,.09,.30)[generation%4]
        angle = np.arctan2(vy,vx)+.32*scale*phase[0]
        speed = np.hypot(vx,vy)*(1+.17*scale*phase[1])
        fields = dict(vx=speed*cos(angle),vy=speed*sin(angle),
                      orientation=cfg.orientation+.70*scale*phase[2],
                      gap=cfg.gap+.16*scale*phase[3],spin=cfg.spin+.18*scale*phase[4])
        options = {**parent,**{name:float(np.clip(value,*FIELDS[name])) for name,value in fields.items()}}
        if generation <= 8:
            # Scalar probes identify stable phase and spin neighborhoods.
            name,delta = [("orientation",-.045),("orientation",.023),("spin",.006),("spin",-.009),
                          ("vx",5),("vy",-8),("gap",.008),("gap",-.011)][generation-1]
            value = {"vx":vx,"vy":vy}.get(name,getattr(cfg,name,0))
            options = {**parent,name:float(np.clip(value+delta,*FIELDS[name]))}
        if generation>8 and generation%8 in {2,6}:
            # Optimize the existing mechanical inward-feed response, within
            # a narrow envelope around the user's reference parameters.
            name = "feed_limit" if generation%8==2 else "feed_response"
            nominal = getattr(base,name)
            value = nominal * (1+.12*phase[3])
            options = {**parent,name:float(np.clip(value,*FIELDS[name]))}
        if not project["seed_locked"] and generation%8==0:
            alternate = 296 if generation==8 and base.seed!=296 else (base.seed+generation//8)%(2**32)
            options = {**initial,"seed":alternate}
        evaluate(options)

    candidates = sorted(history["valid"].values(),key=rank)
    # Preserve a renderable alternative and the longest observed opening.
    ranked = candidates[:6]
    for extra in (next((c for c in candidates if c["export_ready"]),None),
                  max(candidates,key=lambda c:c["longest_spacious"],default=None)):
        if extra is not None and extra not in ranked:
            ranked.append(extra)
    return ranked, diagnostic()
