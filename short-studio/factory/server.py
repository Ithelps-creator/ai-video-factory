"""Loopback-only application API and durable single-worker queue."""
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading
import time
from urllib.parse import unquote, urlsplit
import uuid

from intelligence import ENTERTAINMENT_VERSION, INTELLIGENCE_MODES, MODES, STYLES, audit, validate, write

ROOT=Path(__file__).resolve().parent
JOBS=ROOT/"jobs"
JOBS.mkdir(exist_ok=True)
PUBLIC=ROOT.parent.parent/"remotion-project/public"
ID=re.compile(r"job-[a-f0-9]{12}")
PORT=int(os.environ.get("FACTORY_PORT","8765"))
LOCK=threading.RLock()
ACTIVE={}
PUBLISHER=None
CANCELLING=set()
LEGACY={
 "lift":("How do airplane wings generate lift?",ROOT.parent/"episodes/airplane-lift/airplane-lift-motion.mp4"),
 "hole":("What happens if you fall into a black hole?",ROOT.parent/"episodes/fall-into-a-black-hole/motion-preview.mp4"),
}
MEDIA_FILES={
 "preview":("previewFile","browser-preview.webm"),
 "thumb":("thumbnailFile","thumbnail.jpg"),
}

def file_json(path):
    return json.loads(path.read_text())

def settings(body):
    topic=" ".join(str(body.get("topic","")).split())
    extra=" ".join(str(body.get("instructions","")).split())
    duration=int(body.get("duration",50))
    speed=float(body.get("speed",1.15))
    style=body.get("style","cinematic")
    language=body.get("language","en-us")
    if not 3<=len(topic)<=180 or len(extra)>800:
        raise ValueError("Enter a topic (3–180 characters) and at most 800 characters of direction")
    if duration not in (45,50,55,60) or not .95<=speed<=1.25 or style not in STYLES or language not in ("en-us","en-gb"):
        raise ValueError("Invalid production settings")
    result = dict(topic=topic,instructions=extra,duration=duration,speed=speed,style=style,language=language)
    if body.get("intelligence"):
        if body["intelligence"] not in INTELLIGENCE_MODES:
            raise ValueError("Unknown factory intelligence mode")
        result["intelligence"] = body["intelligence"]
    return result

def state(d,**update):
    p=d/"state.json"
    write(p,{**file_json(p),**update})

def export_configuration(d, output):
    path=(d/output).with_suffix(".timeline.json")
    return path if path.is_file() else d/"motion-timeline.json"

def reap(id, process):
    code=process.wait()
    with LOCK:
        ACTIVE.pop(id,None)
        cancelled=id in CANCELLING and code in (-signal.SIGINT,130)
        CANCELLING.discard(id)
        d=JOBS/id
        if file_json(d/"state.json")["status"] in ("running","cancelling"):
            if cancelled:
                state(d,status="cancelled",stage="Cancelled",finished=time.time())
            else:
                state(d,status="error",error=f"Worker exited ({code}). Retry to resume cached stages.",finished=time.time())

def create_job(body):
    cfg = settings(body)
    d = JOBS / ("job-" + uuid.uuid4().hex[:12])
    d.mkdir()
    write(d / "request.json", cfg)
    write(d / "state.json", dict(status="new", created=time.time(), step=0, stage="Starting"))
    return d


def start(d, *, env=None, background=True):
    if ACTIVE:
        raise ValueError("One job is already running. Wait or cancel it before starting another.")
    state(d,status="running",stage="Starting local worker",started=time.time(),finished=None,error=None)
    try:
        with (d/"run.log").open("a") as out:
            p=subprocess.Popen([sys.executable,"-u",str(ROOT/"worker.py"),str(d)],
                               stdout=out,stderr=subprocess.STDOUT,start_new_session=True,env=env)
    except OSError as exc:
        state(d,status="error",stage="Worker did not start",error=str(exc),finished=time.time())
        raise
    ACTIVE[d.name]=p
    try:
        (d/"worker.pid").write_text(str(p.pid))
    except OSError as exc:
        print(f"Could not record worker PID for {d.name}: {exc}",file=sys.stderr,flush=True)

    if background:
        threading.Thread(target=reap,args=(d.name,p),daemon=True).start()
    return p

def detail(d, include_previews=True):
    with LOCK:
        result=file_json(d/"state.json")
        if result["status"]=="running" and d.name in CANCELLING:
            result.update(status="cancelling",stage="Cancelling")
    result.update(id=d.name,request=file_json(d/"request.json"))
    plan=d/"plan.json"
    if plan.is_file():
        result["plan"]=file_json(plan)
        if include_previews:
            previews=[]
            for index in range(1,len(result["plan"]["scenes"])+1):
                name=f"scene-{index:02d}.webp"
                try:
                    stamp=(PUBLIC/d.name/"stills"/name).stat()
                    url=f"/media/{d.name}/{name}?v={stamp.st_mtime_ns}-{stamp.st_size}" if stamp.st_size else None
                except FileNotFoundError:
                    url=None
                previews.append(url)
            result["scenePreviews"]=previews
    research=d/"research.json"
    if research.is_file() and result.get("plan", {}).get("story_version") != ENTERTAINMENT_VERSION:
        result["sources"]=[{k:s[k] for k in ("title","url")} for s in file_json(research)]
    log=d/"run.log"
    if log.exists():
        with log.open("rb") as f:
            f.seek(max(0,log.stat().st_size-14000))
            result["log"]=f.read().decode(errors="replace")
    if result.get("output"):
        result["video"]=f"/media/{d.name}/video"
        if export_configuration(d,result["output"]).is_file():
            result["configuration"]=f"/media/{d.name}/configuration"
    for route,(field,legacy) in MEDIA_FILES.items():
        if (d/result.get(field,legacy)).is_file():
            result[route]=f"/media/{d.name}/{route}"
    return result


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def json(self, obj, code=200):
        data=json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type","application/json")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_file(self,p):
        if not p.is_file():
            self.send_error(404)
            return
        size=p.stat().st_size
        start,end=0,size-1
        code=200
        if self.headers.get("Range"):
            m=re.fullmatch(r"bytes=(\d+)-(\d*)",self.headers["Range"])
            if not m:
                self.send_error(416)
                return
            start=int(m[1]); end=min(end,int(m[2])) if m[2] else end
            if start>end:
                self.send_error(416)
                return
            code=206
        self.send_response(code)
        self.send_header("Content-Type",mimetypes.guess_type(p.name)[0] or "application/octet-stream")
        self.send_header("Content-Length",str(end-start+1))
        self.send_header("Accept-Ranges","bytes")
        self.send_header("X-Content-Type-Options","nosniff")
        if code==206:
            self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with p.open("rb") as f:
                f.seek(start)
                while start<=end:
                    data=f.read(min(256*1024,end-start+1))
                    if not data: break
                    self.wfile.write(data)
                    start+=len(data)
        except (BrokenPipeError,ConnectionResetError):
            pass

    def do_GET(self):
        path=unquote(urlsplit(self.path).path)
        if path == "/api/physics" or path.startswith("/api/physics/"):
            if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
                return self.send_error(404)
            from physics_studio import api
            try:
                return api.get(self, path)
            except (OSError, ValueError, KeyError, StopIteration):
                return self.json({"error":"Physics item is unavailable."},404)
        if path in ("/physics.js", "/physics.css", "/reverb.js"):
            return self.send_file(ROOT/"static"/path[1:])
        if path in ("/","/app.js","/publisher.js","/style.css","/legacy-lift.jpg","/legacy-hole.jpg"):
            return self.send_file(ROOT/"static"/("index.html" if path=="/" else path[1:]))
        if path == "/api/publisher" or path.startswith("/publisher-media/"):
            if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
                return self.send_error(404)
            if not PUBLISHER:
                return self.json({"error":"The publishing module is unavailable. Check the local server log."},503)
            try:
                return PUBLISHER.get(self, path)
            except (OSError, ValueError):
                return self.send_error(404)
        if path=="/api/jobs":
            jobs=[]
            for d in sorted(JOBS.iterdir(),key=lambda d:d.stat().st_mtime,reverse=True):
                if ID.fullmatch(d.name) and (d/"state.json").is_file():
                    item=detail(d, include_previews=False)
                    jobs.append({key:item.get(key) for key in ("id","request","stage","status","video","preview","thumb","qa","started")})
            return self.json({"jobs":jobs,"legacy":[{"title":title,"video":f"/legacy/{key}","thumb":f"/legacy-{key}.jpg"} for key,(title,p) in LEGACY.items() if p.is_file()]})
        parts=path.strip("/").split("/")
        if len(parts)==2 and parts[0]=="legacy" and parts[1] in LEGACY:
            return self.send_file(LEGACY[parts[1]][1])
        if len(parts)>=3 and ID.fullmatch(parts[1] if parts[0]=="media" else parts[2]):
            if parts[:2]==["api","jobs"] and len(parts)==3 and (JOBS/parts[2]/"state.json").exists():
                return self.json(detail(JOBS/parts[2]))
            if parts[0]=="media" and len(parts)==3:
                d=JOBS/parts[1]
                if (d/"state.json").exists():
                    if parts[2]=="video":
                        name=file_json(d/"state.json").get("output")
                        if name: return self.send_file(d/name)
                    if parts[2] in MEDIA_FILES:
                        field,legacy=MEDIA_FILES[parts[2]]
                        return self.send_file(d/file_json(d/"state.json").get(field,legacy))
                    if parts[2]=="configuration":
                        output=file_json(d/"state.json").get("output")
                        if output: return self.send_file(export_configuration(d,output))
                    if re.fullmatch(r"scene-\d{2}\.webp",parts[2]):
                        return self.send_file(PUBLIC/d.name/"stills"/parts[2])
        self.send_error(404)

    def do_POST(self):
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}",f"localhost:{PORT}") or self.headers.get("Origin") not in (None,f"http://127.0.0.1:{PORT}",f"http://localhost:{PORT}"):
            return self.json({"error":"Only the local application can modify jobs"},403)
        path=urlsplit(self.path).path
        if path.startswith("/api/physics/"):
            from physics_studio import api
            try:
                if path in {"/api/physics/upload","/api/physics/impulse"}:
                    return api.post(self, path, None)
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=32768 or self.headers.get_content_type()!="application/json":
                    raise ValueError("Expected a small JSON request.")
                return api.post(self, path, json.loads(self.rfile.read(length)))
            except Exception as exc:
                print(f"Physics action failed: {exc}", file=sys.stderr, flush=True)
                self.close_connection = True
                return self.json({"error":str(exc) if isinstance(exc, ValueError) else "Physics action failed. Check the local server log."},400)
        if self.headers.get_content_type()!="application/json":
            return self.json({"error":"Expected JSON"},415)
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 0<length<=16384:
                raise ValueError("Request size invalid")
            body=json.loads(self.rfile.read(length))
            path=urlsplit(self.path).path
            if path.startswith("/api/publisher/"):
                if (self.headers.get("Origin") not in
                        (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}")
                        or self.headers.get("X-Factory-Publisher") != "1"):
                    return self.json({"error":"Publishing mutations require the local dashboard"},403)
                if not PUBLISHER:
                    return self.json({"error":"The publishing module is unavailable. Check the local server log."},503)
                return self.json(PUBLISHER.post(path.removeprefix("/api/publisher/"), body))
            with LOCK:
                if path=="/api/jobs":
                    if ACTIVE:
                        raise ValueError("A job is already running")
                    d=create_job(body)
                    start(d)
                    return self.json({"id":d.name},201)
                m=re.fullmatch(r"/api/jobs/(job-[a-f0-9]{12})/(cancel|retry|scene|rerender)",path)
                if not m or not (JOBS/m[1]/"state.json").is_file():
                    return self.json({"error":"Job not found"},404)
                d=JOBS/m[1]
                if m[2]=="cancel":
                    process=ACTIVE.get(d.name)
                    if not process:
                        raise ValueError("The job is not running")
                    if d.name not in CANCELLING:
                        os.killpg(process.pid,signal.SIGINT)
                        CANCELLING.add(d.name)
                    return self.json({"id":d.name})
                if ACTIVE:
                    raise ValueError("A job is already running")
                if m[2]=="scene":
                    plan=file_json(d/"plan.json")
                    index=int(body["index"])
                    if not 0<=index<len(plan["scenes"]):
                        raise ValueError("Scene index invalid")
                    scene=plan["scenes"][index]
                    for key in ("narration","image","motion","label"):
                        if key in body:
                            scene[key]=str(body[key])
                    entertainment = plan.get("story_version") == ENTERTAINMENT_VERSION
                    sources = [] if entertainment else file_json(d/"research.json")
                    validate(plan,file_json(d/"request.json"),sources)
                    if entertainment:
                        plan["editorial_review"] = {"status": "edited_after_generation"}
                    else:
                        audit(plan,sources)
                    write(d/"plan.json",plan)
                    if body.get("regenerate"):
                        # Keep the original cached image and use a persistent per-scene seed nonce.
                        nonce=d/"seed-nonces.json"
                        data=file_json(nonce) if nonce.exists() else {}
                        data[str(index)]=uuid.uuid4().hex
                        write(nonce,data)
                    else:
                        return self.json(detail(d))
                if m[2]=="rerender":
                    (d/"render-key.txt").unlink(missing_ok=True)
                    state(d,renderKey=None,renderCandidate=None)
                start(d)
                return self.json({"id":d.name})
        except (ValueError,KeyError,TypeError,OSError) as exc:
            return self.json({"error":str(exc)},409)

    def log_message(self,fmt,*args):
        pass


if __name__=="__main__":
    server=ThreadingHTTPServer(("127.0.0.1",PORT),Handler)
    for d in JOBS.iterdir():
        if ID.fullmatch(d.name) and (d/"state.json").exists() and file_json(d/"state.json")["status"] in ("running","cancelling"):
            state(d,status="error",error="App restarted. Retry to resume cached stages.")
    sys.path.insert(0, str(ROOT.parent / "tools"))
    try:
        from factory_publisher import Publisher
        PUBLISHER = Publisher(ROOT.parent, lambda: bool(ACTIVE))
    except Exception as error:
        print(f"Publisher unavailable ({type(error).__name__}); production is still available.", flush=True)
    print(f"AI Video Factory · http://127.0.0.1:{PORT}",flush=True)
    server.serve_forever()
