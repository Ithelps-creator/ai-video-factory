"""Exercise the real dashboard API using a temporary project store."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
from urllib.request import Request, urlopen

from .engines import ROOT


def main():
    source = Path(sys.argv[1])
    with TemporaryDirectory(prefix=".studio-test-", dir=ROOT/".scratch") as directory:
        os.environ["PHYSICS_STUDIO_DATA"] = directory
        sys.path.insert(0, str(ROOT/"factory"))
        import server
        http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        server.PORT = http.server_port
        Thread(target=http.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{http.server_port}"

        def get(path):
            return urlopen(base+path, timeout=45).read()

        def post(path, body):
            return json.load(urlopen(Request(base+"/api/physics/"+path, json.dumps(body).encode(),
                                              {"Content-Type":"application/json"}), timeout=45))

        def run(project, kind):
            item = post("submit", dict(project=project, kind=kind))
            while True:
                time.sleep(.35)
                item = json.loads(get("/api/physics/jobs/"+item["id"]))
                if item["status"] in ("completed", "failed", "canceled", "interrupted"):
                    break
            assert item["status"] == "completed", item
            media = get("/api/physics/jobs/"+item["id"]+"/media")
            assert len(media)>1000
            print(kind, item.get("duration"), item.get("visual_cache_hit"), len(media), flush=True)
            return item

        try:
            assert b"Physics Animation" in get("/")
            assert b"Generate New Variation" in get("/") and len(get("/physics.js")) > 1000
            assert "jobs" in json.loads(get("/api/jobs"))
            p = json.loads(get("/api/physics"))["defaults"]
            asset = json.load(urlopen(Request(base+"/api/physics/upload",source.read_bytes(),
                                             {"X-File-Name":"test"+source.suffix}), timeout=45))
            assert asset["waveform"] and asset["duration"]>60
            p.update(asset=asset["id"], start=35, end=110, height=480)
            p=post("save", {"project":p})
            assert json.loads(get("/api/physics"))["projects"][0]["id"]==p["id"]
            still=urlopen(Request(base+"/api/physics/still",json.dumps({"project":p}).encode(),
                                  {"Content-Type":"application/json"})).read()
            assert still.startswith(b"\xff\xd8")
            run(p,"muffled")
            ending=run(p,"ending")
            assert ending["duration"] < 10 and ending["timing"]["clip_start_sample"] > 0
            assert ending["timing"]["visible_escape"] == ending["first_visible_frame"]/60
            assert len(ending["timing"]["crossings"]) > 10
            first=run(p,"render")
            second=run({**p,"audio":{"volume":.9}},"render")
            assert not first["visual_cache_hit"] and second["visual_cache_hit"]
            assert first["simulation"]==second["simulation"] and first["timing"]==second["timing"]
            assert ending["timing"]["crossings"] == first["timing"]["crossings"]
            metadata=json.loads(get("/api/physics/jobs/"+second["id"]+"/metadata"))
            assert metadata["timing"]==second["timing"]
            item=post("submit", dict(project=p, kind="search", attempts=32))
            post("cancel", {"id":item["id"]})
            deadline=time.monotonic()+15
            while time.monotonic()<deadline:
                item=json.loads(get("/api/physics/jobs/"+item["id"]))
                if item["status"]=="canceled":
                    break
                time.sleep(.2)
            assert item["status"]=="canceled", item
            print("HTTP integration, guarded render and audio-only video cache reuse verified.", flush=True)
        finally:
            http.shutdown()
            http.server_close()


if __name__=="__main__":
    main()
