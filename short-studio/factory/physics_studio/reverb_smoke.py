"""Guarded local HTTP check for three audition modes and final-render parity."""
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
from urllib.request import Request, urlopen
import wave

import numpy as np

from .audit_audio import aligned, samples
from .engines import ROOT


def main():
    source=Path(sys.argv[1])
    with TemporaryDirectory(prefix=".reverb-smoke-",dir=ROOT/".scratch") as tmp:
        os.environ["PHYSICS_STUDIO_DATA"]=tmp
        sys.path.insert(0,str(ROOT/"factory"))
        import server
        http=server.ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
        server.PORT=http.server_port
        Thread(target=http.serve_forever,daemon=True).start()
        base=f"http://127.0.0.1:{http.server_port}"
        url=base+"/api/physics"

        def read(path):
            return json.loads(urlopen(url+path,timeout=20).read())

        def post(path, body):
            return json.load(urlopen(Request(url+path,json.dumps(body).encode(),
                                             {"Content-Type":"application/json"}),timeout=30))

        def upload(path, payload, name):
            return json.load(urlopen(Request(url+path,payload,{"X-File-Name":name}),timeout=30))

        def run(project, kind, **kwargs):
            job=post("/submit",dict(project=project,kind=kind,**kwargs))
            for _ in range(400):
                time.sleep(.25)
                state=read("/jobs/"+job["id"])
                if state["status"] in {"completed","failed","canceled","interrupted"}:
                    assert state["status"]=="completed",state
                    report=Path(tmp)/"jobs"/state["id"]/"render.log"
                    time.sleep(.35)
                    resource=[line for line in report.read_text().splitlines() if "peak sampled group RSS" in line]
                    if resource:
                        print(resource[-1],flush=True)
                    return state
            raise RuntimeError("Guarded studio job timed out.")

        try:
            assert b"Reverb Studio" in urlopen(base).read()
            assert b"AudioContext" in urlopen(base+"/reverb.js").read()
            p=read("")["defaults"]
            library=read("/reverb")
            asset=upload("/upload",source.read_bytes(),"review.mp3")
            p.update(asset=asset["id"],start=35,end=110,height=480,
                     reverb=library["presets"]["Soft Hall"]["settings"])
            raw=io.BytesIO()
            with wave.open(raw,"wb") as out:
                out.setparams((1,2,48000,0,"NONE",""))
                ir=np.zeros(4800,dtype="<i2")
                ir[300]=8000
                out.writeframes(ir.tobytes())
            uploaded=upload("/impulse",raw.getvalue(),"pulse.wav")
            b={**library["presets"]["Large Warm Hall"]["settings"],"ir":uploaded["id"]}
            saved=post("/reverb-save",{"name":"Custom impulse smoke","settings":b})
            assert read("/reverb")["custom"][0]["settings"]==saved["settings"]
            p=post("/save",{"project":p})
            assert read("")["projects"][0]["reverb"]==p["reverb"]
            for mode,start,end in (("hall",.7,2.2),("transition",.6,4),("sync",0,5)):
                job=run(p,"reverb-preview",mode=mode,preview_start=start,preview_end=end,alternate=b)
                manifest=read("/jobs/"+job["id"]+"/reverb")
                assert set(manifest["tracks"])=={"A","B","Dry"}
                paths=[urlopen(url+f"/jobs/{job['id']}/reverb-{side}").read() for side in manifest["tracks"]]
                assert len(set(paths))==3
                assert bool(manifest["video"])==(mode=="sync")
                print(mode,"A/B plus bypass",manifest["duration"],flush=True)
            if "--preview-only" in sys.argv:
                before=set((Path(tmp)/"cache").glob("reverb-*.wav"))
                run(p,"reverb-preview",mode="sync",preview_start=0,preview_end=5,alternate=b)
                assert before==set((Path(tmp)/"cache").glob("reverb-*.wav"))
                print("Repeated sync preview reused all three audio cache entries.",flush=True)
                return
            render=run(p,"render")
            path=Path(tmp)/"jobs"/render["id"]/render["output"]
            audition=run(p,"reverb-preview",mode="sync",clip=render["id"],preview_start=1,preview_end=5,alternate=b)
            wav=Path(tmp)/"jobs"/audition["id"]/"reverb-A.wav"
            a=samples(path)[48000:5*48000]
            b=samples(wav)
            match=aligned(a,b,slice(1000,len(b)-1000))
            assert match["reference_delay_samples"]==0 and match["pearson"]>.98,match
            changed=run({**p,"reverb":library["presets"]["Plate"]["settings"]},"render")
            assert changed["visual_cache_hit"] and changed["timing"]["crossings"]==render["timing"]["crossings"]
            print("Export/audition parity, zero audio lag, visual cache reuse:",match,flush=True)
        finally:
            http.shutdown();http.server_close()


if __name__=="__main__":
    main()
