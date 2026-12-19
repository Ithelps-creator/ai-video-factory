"""Bounded search over real trajectories and unmodified source offsets."""
from dataclasses import asdict
import math
from pathlib import Path

import numpy as np

from .acoustic_state import observe
from .audio import visible_escape

DIRECTIONS={"outward","inward","final","beat","climax"}


def markers(raw):
    if not isinstance(raw,list) or len(raw)>16:
        raise ValueError("Use up to 16 music markers.")
    result=[]
    for item in raw:
        if item["kind"] not in DIRECTIONS:
            raise ValueError("Unknown marker direction.")
        t,p,tol=(float(item.get(k,d)) for k,d in (("time",0),("priority",1),("tolerance",.04)))
        if not 0<=t<=7200 or not .1<=p<=5 or not .001<=tol<=1:
            raise ValueError("Invalid marker time, priority or tolerance.")
        result.append(dict(kind=item["kind"],time=t,priority=p,tolerance=tol))
    return sorted(result,key=lambda m:m["time"])


def event_clock(world_class, config, duration, frames, fps):
    _, events, world = observe(config,duration,world_class)
    visible = visible_escape(frames,fps)
    clearance = next((e.time for e in reversed(world.events) if e.kind == "pass"), None)
    result = []
    for event in events:
        final = event.ring is None and visible is not None and clearance is not None
        timestamp = clearance if final else event.time
        result.append(dict(kind="final" if final else "outward" if event.outside else "inward",
                           time=timestamp, frame_time=visible if final else math.ceil(timestamp*fps-1e-9)/fps,
                           enclosure=True, reason=event.reason))
    if visible is not None and clearance is not None and not any(e["kind"]=="final" for e in result):
        result.append(dict(kind="final", time=clearance, frame_time=visible, enclosure=False,
                           reason="final clearance while already outside"))
    return sorted(result,key=lambda event:event["time"])


def accepts(marker,event):
    if marker["kind"]=="beat":
        return True
    if marker["kind"]=="climax":
        return event["kind"] in {"outward","final"}
    if marker["kind"] == "outward" and event["kind"] == "final":
        return event.get("enclosure", False)
    return marker["kind"]==event["kind"]


def fit(targets, events, offset):
    """Ordered matching. A physical event can serve only one musical marker."""
    n=len(events)
    prev=[(0.,[]) for _ in range(n+1)]
    for marker in targets:
        miss=8*marker["priority"]
        row=[(prev[0][0]+miss,prev[0][1]+[None])]
        for j,event in enumerate(events,1):
            candidates=[row[j-1],(prev[j][0]+miss,prev[j][1]+[None])]
            if accepts(marker,event):
                error=(offset+event["time"])-marker["time"]
                cost=marker["priority"]*min(12,abs(error)/marker["tolerance"])
                candidates.append((prev[j-1][0]+cost,prev[j-1][1]+[event]))
            row.append(min(candidates,key=lambda c:c[0]))
        prev=row
    return prev[-1]


def best_offset(targets,events,low,high,fps):
    if high<low or not targets:
        return None
    points={low,high}
    for m in targets:
        for e in events:
            if accepts(m,e):
                offset=m["time"]-e["time"]
                points.add(min(high,max(low,offset)))
    # Cheap independent fit prefilters anchors before exact ordered matching.
    def coarse(o):
        return sum(m["priority"]*min(8,min((abs(o+e["time"]-m["time"])/m["tolerance"]
                              for e in events if accepts(m,e)),default=8)) for m in targets)
    ranked=sorted(points,key=coarse)[:48]
    offset,(score,chosen)=min(((o,fit(targets,events,o)) for o in ranked),key=lambda row:row[1][0])
    rows=[]
    for m,e in zip(targets,chosen):
        error=None if e is None else round(1000*(offset+e["time"]-m["time"]),3)
        rows.append({**m,"actual":None if e is None else offset+e["time"],"video_time":None if e is None else e["time"],
                     "frame_time": None if e is None else e.get("frame_time"), "error_ms":error,"within_tolerance":error is not None and abs(error)<=m["tolerance"]*1000,
                     "within_frame":error is not None and abs(error)<=1000/fps})
    return dict(offset=offset,score=score,markers=rows,within_frame=sum(r["within_frame"] for r in rows),
                within_tolerance=sum(r["within_tolerance"] for r in rows))


def enclosure_agreement(targets, events, offset, duration, matched):
    """Measure time in the requested state and list unrequested physical transitions."""
    directions = {"outward", "inward"}
    requested = {m["time"]-offset: m["kind"] == "outward"
                 for m in targets if m["kind"] in directions and 0 <= m["time"]-offset <= duration}
    actual = {e["time"]: e["kind"] in {"outward", "final"}
              for e in events if e["kind"] in directions | {"final"} and e.get("enclosure", True) and 0 <= e["time"] <= duration}
    if not requested or duration <= 0:
        return None, []
    expected_outside = outside = False
    previous = matching = 0.
    for time in sorted({*requested, *actual, duration}):
        if outside == expected_outside:
            matching += time-previous
        expected_outside = requested.get(time, expected_outside)
        outside = actual.get(time, outside)
        previous = time
    expected_times = {row["video_time"] for row in matched
                      if row["kind"] in directions and row["within_tolerance"]}
    return matching/duration, sorted(time for time in actual if time not in expected_times)


def search(project,engine,targets,asset_end,budget,cache,progress,check_cancel):
    from .storage import DATA, digest, physical, read, write
    from .engines import FIELDS
    registry=DATA/"music-trajectories"
    registry.mkdir(parents=True,exist_ok=True)
    initial=dict(project["physics"])
    rng=np.random.default_rng(int(initial.get("seed",277))+113)
    candidates=[]
    tried=set()
    full_end=min(asset_end,project["end"] or asset_end)
    attempts=0

    def evaluate(options):
        nonlocal attempts
        check_cancel()
        config=engine.settings(options,{})
        key=digest([engine.version,"enclosure-V5",physical(config),project["tail"],project["fps"]])
        if key in tried:
            return
        tried.add(key)
        attempts+=1
        try:
            saved=registry/(key+".json")
            if saved.is_file():
                data=read(saved)
            else:
                world,frames,metrics=engine.simulate(config,project["tail"],cache)
                stride=60//project["fps"]
                duration=(len(frames)-len(frames)%stride)/60
                events=event_clock(type(world),config,duration,frames,project["fps"])
                data=dict(options=options,duration=duration,events=events,metrics=metrics,base=initial)
                write(saved,data)
            low=project["start"]
            available=full_end-data["duration"]
            offset_search=project.get("allow_offset_search")
            high=available if offset_search is None else min(available,low+2 if offset_search else low)
            if high < low and low-high < .00002:
                high = low
            result=best_offset(targets,data["events"],low,high,project["fps"])
            if result:
                agreement, unexpected = enclosure_agreement(
                    targets, data["events"], result["offset"], data["duration"], result["markers"])
                ends = [e["time"] for e in data["events"] if e["kind"] == "inward"]
                spans = [(e["time"], next((t for t in ends if t > e["time"]), data["duration"]))
                         for e in data["events"] if e["kind"] in {"outward", "final"}]
                result.update(state_agreement=agreement, unexpected=unexpected, events=data["events"],
                              longest_spacious=max((end-start for start,end in spans), default=0))
                if project.get("sections"):
                    duration_error=full_end-result["offset"]-data["duration"]
                    result["duration_error"]=duration_error
                    result["score"] += 20*abs(duration_error)

                if agreement is not None and offset_search is not None:
                    result["score"] += 10*(1-agreement)+.25*len(unexpected)
                candidates.append({**result,"physics":options,"duration":data["duration"],
                                   "final_escape":data["metrics"]["final_escape"],"seed":config.seed})
        except (ValueError,RuntimeError):
            pass
        progress(attempts,budget)

    def exact(candidate):
        return (candidate["within_frame"] == len(targets)
                and (candidate["state_agreement"] is None or not candidate["unexpected"]))

    evaluate(initial)
    if candidates and exact(candidates[0]):
        return candidates
    # Try already verified parameter sets before spending budget on new motion.
    for path in sorted(registry.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)[:32]:
        if attempts>=min(5,budget):
            break
        item=read(path)
        if {k:v for k,v in item.get("base",{}).items() if k!="seed"}=={k:v for k,v in initial.items() if k!="seed"}:
            evaluate(item["options"])
    seed=int(initial.get("seed",277))
    seed_count=max(2,(budget-attempts)//2)
    for alternate in [277,296,256,*range(seed+1,seed+seed_count+2)]:
        if attempts>=max(2,budget//2):
            break
        evaluate({**initial,"seed":alternate%(2**32)})
        if any(exact(c) for c in candidates):
            break
    if project.get("sections") and not any(exact(c) for c in candidates):
        baseline=engine.settings(initial,{})
        _,_,vx,vy=baseline.balls[0]
        # Probe independent axes before coupling them in local refinement.
        for field, value in [("orientation",baseline.orientation+.020), ("orientation",baseline.orientation-.045),
                             ("spin",baseline.spin+.006), ("spin",baseline.spin-.012),
                             ("vx",vx+5), ("vy",vy-8), ("gap",baseline.gap+.008)]:
            if attempts>=budget-2:
                break
            evaluate({**initial,field:float(np.clip(value,*FIELDS[field]))})
    # Refine the best valid trajectory using small bounded physical perturbations.
    refinements=0
    while attempts<budget and refinements<budget*3 and not any(exact(c) for c in candidates):
        shortlist=sorted(candidates,key=lambda c:c["score"])[:2]
        best=shortlist[refinements%len(shortlist)]["physics"] if shortlist else initial
        refinements+=1
        base=engine.settings(best,{})
        _,_,vx,vy=base.balls[0]
        ramp=1/(1+attempts/8)
        options={**best,"vx":float(np.clip(vx+rng.uniform(-65,65)*ramp,-2500,2500)),
                 "vy":float(np.clip(vy+rng.uniform(-65,65)*ramp,-2500,2500)),
                 "orientation":float(np.clip(base.orientation+rng.uniform(-.20,.20)*ramp,-2*math.pi,2*math.pi)),
                 "gap":float(np.clip(base.gap+rng.uniform(-.08,.08)*ramp,.14,2)),
                 "spin":float(np.clip(base.spin+rng.uniform(-.08,.08)*ramp,-1.2,1.2))}
        evaluate(options)
    return sorted(candidates,key=lambda c:(c["score"],-c["within_frame"]))[:8]
