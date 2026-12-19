#!/usr/bin/env python3
"""IST-gated overnight Codex supervisor. No interactive approval."""
import argparse
from datetime import datetime, timedelta
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import threading
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
IST = ZoneInfo("Asia/Kolkata")
BASE = ROOT / ".overnight"
LABEL = "local.portable-avf.overnight"
CLI = Path(shutil.which("codex") or "codex")
STATE = BASE/"state.json"
CLI_HOME = BASE/"cli-home"
PAUSE = BASE/"paused"
FORMAT = ("improvements", "modified_files", "tests", "sample_videos", "unresolved", "next_steps")
QUOTA = re.compile(r"usage_limit_reached|usage limit|rate limit|rate_limit_exceeded|\b429\b|quota exceeded|too many requests", re.I)
PERMANENT = re.compile(r"unauthorized|invalid authentication|not logged in|unknown (argument|option)|unrecognized (argument|option)|forbidden|\b(401|403)\b", re.I)
STOP = threading.Event()
PDF_PYTHON = Path(sys.executable)
QUOTA_PDF_NIGHT = "2026-12-04"
REPORT_SECTIONS = ("Completed improvements", "Modified files", "Test results", "Generated sample videos",
                   "Unresolved issues", "Recommended next steps")


def clock():
    return datetime.now(IST)


def cutoff_hour(now):
    if now.date().isoformat() in {"2026-12-03", "2026-12-04"}:
        return 17
    return 7


def in_window(now):
    return 0 <= now.hour < cutoff_hour(now)


def cutoff(now):
    return now.replace(hour=cutoff_hour(now), minute=0, second=0, microsecond=0)


def write(path, text):
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temp.write_text(text)
    temp.replace(path)


def load():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(state):
    write(STATE, json.dumps(state, indent=2)+"\n")


def checkpoint(note):
    run = subprocess.run([sys.executable, str(ROOT/"tools/checkpoint.py"), "save", note],
                         cwd=ROOT, capture_output=True, text=True, timeout=60)
    print(run.stdout+run.stderr, end="", flush=True)
    if run.returncode:
        raise RuntimeError("Source checkpoint failed")
    return subprocess.check_output(
        ["/usr/bin/git", "--git-dir", str(ROOT/".checkpoints/history.git"),
         "rev-parse", "checkpoints"], text=True).strip()


def changed(before, after):
    if before == after:
        return []
    return subprocess.check_output(
        ["/usr/bin/git", "--git-dir", str(ROOT/".checkpoints/history.git"),
         "diff", "--name-status", before, after], text=True).splitlines()


def report_entries(records, key):
    entries = []
    for run in records:
        details = run.get("summary", {}).get(key, [])
        entries.extend(details if isinstance(details, list) else [])
        if key == "modified_files":
            entries.extend(run.get("git_changes", []))
        if key == "sample_videos":
            entries.extend(run.get("videos", []))
        if key == "unresolved" and run.get("failure"):
            entries.append(run["failure"])
    return list(dict.fromkeys(str(item).replace("\n"," ") for item in entries if item))


def quota_jobs(start, end):
    """Use recorded local job state when a quota-limited slice has no summary."""
    entries = []
    for path in sorted((ROOT/"factory/jobs").glob("job-*/state.json")):
        try:
            state = json.loads(path.read_text())
            if not any(start.timestamp() <= (state.get(key) or 0) <= end.timestamp()
                       for key in ("created","started","finished")):
                continue
            request = json.loads(path.with_name("request.json").read_text())
            if request.get("instructions"):
                continue
            details = f"{request['topic']} [{path.parent.name}]. {state['status']} — {state['stage']}."
            if state.get("output"):
                details += f" Existing export: {path.parent.relative_to(ROOT)/state['output']}."
            review = path.with_name("editorial-review.json")
            if review.is_file():
                motion = json.loads(review.read_text())
                if "processScenes" in motion:
                    details += f" Planned structured scenes: {len(motion['processScenes'])}."
            entries.append(details)
        except (OSError,ValueError,KeyError,TypeError):
            continue
    return entries


def quota_reports(state):
    if state.get("night") != QUOTA_PDF_NIGHT:
        return
    records = state.get("runs", [])
    previous_pause = -1
    continuously_blocked = False
    folder = ROOT/"reports/overnight"
    for index, row in enumerate(records):
        if row["result"] in {"progress","complete","blocked"}:
            continuously_blocked = False
        if row["result"] != "quota" or continuously_blocked:
            continue
        continuously_blocked = True
        segment = records[previous_pause+1:index+1]
        previous_pause = index
        end = datetime.fromisoformat(row["ended"]).astimezone(IST)
        path = folder/f"quota-{end.strftime('%Y%m%d-%H%M%S-%f')}-IST.pdf"
        if path.is_file():
            continue
        start = datetime.fromisoformat(segment[0]["started"])
        deadline = cutoff(end)
        retry = datetime.fromisoformat(row["retry_at"]) if row.get("retry_at") else None
        next_retry = retry.isoformat() if retry and retry < deadline-timedelta(minutes=2) else "No retry before cutoff"
        sections = {title: report_entries(segment,key)
                    for title,key in zip(REPORT_SECTIONS,FORMAT,strict=True)}
        sections["Title-only jobs and planned animation"] = quota_jobs(start,end)
        payload = {"interrupted":end.isoformat(),"resume":next_retry,"cutoff":deadline.isoformat(),
                   "sections":sections,"log":row.get("log","")}
        try:
            folder.mkdir(parents=True,exist_ok=True)
            subprocess.run([str(PDF_PYTHON),str(Path(__file__).with_name("overnight_pdf.py")),str(path)],
                           input=json.dumps(payload),text=True,check=True,timeout=20)
        except (OSError,subprocess.SubprocessError) as exc:
            print(f"Quota PDF report failed: {exc}",file=sys.stderr,flush=True)


def report(state):
    rows = ["# Overnight development report", "", f"Window date (IST): {state.get('night', clock().date())}",
            f"Last update (IST): {clock().isoformat(timespec='seconds')}",
            f"Status: {state.get('status','Not started')}", ""]
    records = state.get("runs", [])
    if not records:
        rows += ["No Codex development sessions were started in this window.", ""]
    for key, title in zip(FORMAT, REPORT_SECTIONS, strict=True):
        rows += ["## "+title, ""]
        entries = report_entries(records,key)
        rows.extend("- "+item for item in entries)
        if not entries:
            rows.append("- No verified entry recorded.")
        rows.append("")
    rows += ["## Usage-limit interruptions", ""]
    entries = [x for x in records if x.get("result") == "quota"]
    rows.extend(f"- {x['ended']}: paused until {x.get('retry_at','window ended')}. See its execution log."
                for x in entries)
    if not entries:
        rows.append("- None recorded.")
    rows += ["", "## Execution records", ""]
    rows.extend(f"- {x['started']} to {x['ended']}: {x['result']}. Log: `{x['log']}`."
                for x in records)
    rows += ["", "The supervisor writes this report locally. When a session cannot return a summary, "
             "Git differences, detected output files and execution logs are used as evidence.", ""]
    output=ROOT/"OVERNIGHT_REPORT.md"
    write(output,"\n".join(rows))
    if state.get("night"):
        write(BASE/f"report-{state['night']}.md","\n".join(rows))
    quota_reports(state)


def scope_policy(run):
    # Codex's own Full Access remains enabled. A separate macOS write fence
    # limits the outer process and its descendants to project and runtime paths.
    allowed = [ROOT, ROOT.parent/"remotion-project", run, Path("/private/tmp")]
    temp = Path(os.environ.get("TMPDIR", "/private/tmp")).resolve()
    allowed.append(temp)
    def paths(items):
        return " ".join("(subpath "+json.dumps(str(x.resolve()))+")" for x in items)
    config = [
        "(version 1)", "(allow default)", "(deny file-write*)",
        "(allow file-write* "+paths(allowed)+" (literal \"/dev/null\"))",
        "(deny file-write* "+paths([BASE, ROOT/"tools"])+")",
        "(allow file-write* "+paths([run,CLI_HOME])+")",
        "(deny file-write* (literal "+json.dumps(str(CLI_HOME/"auth.json"))+"))",
        "(deny file-write* (literal "+json.dumps(str(Path.home()/".codex/auth.json"))+"))",
        "(deny file-write* "+paths([ROOT/".git", ROOT.parent/"remotion-project/.git"])+")",
    ]
    profile=run/"scope.sb"
    profile.write_text("\n".join(config)+"\n")
    return profile


def cli_args(run):
    return ["/usr/bin/sandbox-exec","-f",str(scope_policy(run)),str(CLI),
            "--no-daemon","--ask-for-approval","never",
            "--disable","apps","--disable","hooks",
            "exec","--ignore-user-config","--sandbox","danger-full-access","--skip-git-repo-check",
            "--ephemeral","--json","--color","never","-C",str(ROOT),
            "--output-schema",str(ROOT/"tools/overnight_schema.json"),
            "--output-last-message",str(run/"final.json"),"-"]


def child_env():
    env={k:v for k,v in os.environ.items() if
         k not in {"OPENAI_API_KEY","OPENAI_BASE_URL","OPENAI_ORG_ID","OPENAI_PROJECT_ID","CODEX_HOME",
                   "CODEX_REMOTE_AUTH_TOKEN","CODEX_REMOTE_URL"} and not k.startswith("GIT_")}
    env["CODEX_HOME"]=str(CLI_HOME)
    env["PATH"]=f"{CLI.parent}:/usr/bin:/bin:/usr/sbin:/sbin"
    env["PYTHONDONTWRITEBYTECODE"]="1"
    env["GIT_OPTIONAL_LOCKS"]="0"
    return env


def facts(log):
    errors=[]
    with log.open(errors="replace") as source:
        for line in source:
            try:
                event=json.loads(line)
            except ValueError:
                if line.strip():
                    errors.append(line.strip())
                continue
            if event.get("type") in {"error","turn.failed","thread.failed"}:
                errors.append(json.dumps(event,ensure_ascii=False))
    message=" ".join(errors)[-12000:]
    if QUOTA.search(message):
        return "quota",message[-900:]
    if PERMANENT.search(message):
        return "permanent",message[-900:]
    return "error",message[-900:]


def descendants(pid):
    try:
        result=subprocess.run(["/bin/ps","-axo","pid=,ppid="],capture_output=True,text=True,check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        # Never let a failed process-tree read prevent terminating the original group.
        print(f"Could not enumerate child processes; terminating the process group: {exc}",
              file=sys.stderr,flush=True)
        return []
    tree={}
    for line in result.stdout.splitlines():
        child,parent=map(int,line.split())
        tree.setdefault(parent,[]).append(child)
    result=[]
    stack=list(tree.get(pid,[]))
    while stack:
        child=stack.pop()
        result.append(child)
        stack.extend(tree.get(child,[]))
    return result


def terminate(process, deadline):
    # Some project tools create their own process groups. Include the process tree.
    pids = descendants(process.pid)
    for sig in (signal.SIGTERM,signal.SIGKILL):
        try:
            os.killpg(process.pid,sig)
        except ProcessLookupError:
            pass
        except PermissionError:
            # A host can forbid signaling process groups while permitting direct signals.
            try:
                process.send_signal(sig)
            except ProcessLookupError:
                pass
        for pid in reversed(pids):
            try:
                os.kill(pid,sig)
            except ProcessLookupError:
                pass
        if sig == signal.SIGTERM:
            remaining=max(0,min(8,(deadline-clock()).total_seconds()-1))
            try:
                process.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                pass
            pids.extend(descendants(process.pid))
    process.wait(timeout=2)


def attempt(state, deadline):
    start=clock()
    end=min(deadline-timedelta(seconds=35),start+timedelta(minutes=24))
    before=checkpoint("Before: overnight Codex slice")
    run=BASE/"runs"/start.strftime("%Y-%m-%d/%H%M%S-%f")
    run.mkdir(parents=True,mode=0o700)
    log=run/"events.jsonl"
    prompt=(ROOT/"tools/overnight_prompt.md").read_text()+(
        f"\n\nIST slice begins {start.isoformat()} and must be checkpointed before {end.isoformat()}. "
        f"The full window ends at {deadline.isoformat()}. Previous supervisor status: {state.get('status','starting')}. "
        "If the watchdog floor or another global issue blocks work, choose a verifiable light task or return blocked.")
    with log.open("w") as output:
        process=subprocess.Popen(cli_args(run),cwd=ROOT,env=child_env(),stdin=subprocess.PIPE,
                                 stdout=output,stderr=subprocess.STDOUT,start_new_session=True,text=True)
        try:
            process.stdin.write(prompt)
            process.stdin.close()
        except BrokenPipeError:
            pass
        while process.poll() is None:
            if STOP.is_set() or PAUSE.exists() or clock()>=end:
                terminate(process,deadline)
                break
            STOP.wait(1)
    result="slice-ended" if STOP.is_set() or PAUSE.exists() or clock()>=end else "error"
    summary={}
    try:
        summary=json.loads((run/"final.json").read_text())
        if not isinstance(summary,dict):
            summary={}
    except (OSError,ValueError):
        pass
    failure=""
    if process.returncode==0 and summary.get("outcome") in ("progress","blocked","complete"):
        result=summary["outcome"]
    elif result!="slice-ended":
        result,failure=facts(log)
        failure=failure or f"Codex exited with {process.returncode} without a structured report."
    after=checkpoint(f"After: overnight Codex slice ({result})")
    videos=[]
    for directory in (ROOT/"episodes",ROOT/"factory/jobs"):
        videos.extend(str(p.relative_to(ROOT)) for p in directory.rglob("*.mp4")
                      if p.is_file() and p.stat().st_mtime >= start.timestamp())
    record=dict(started=start.isoformat(),ended=clock().isoformat(),result=result,
                log=str(log.relative_to(ROOT)),summary=summary,git_changes=changed(before,after),
                videos=videos,failure=failure)
    if result=="quota":
        record["retry_at"]=(clock()+timedelta(minutes=15)).isoformat()
    return record


def serve():
    if not in_window(clock()) or PAUSE.exists():
        return
    with (BASE/"lock").open("a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return
        now=clock()
        if not in_window(now) or PAUSE.exists():
            return
        if not (CLI_HOME/"auth.json").is_file():
            print("Missing existing Codex login. Repair when available; no model session started.",file=sys.stderr)
            state={"night":now.date().isoformat(),"runs":[],"status":"permanent"}
            save(state)
            report(state)
            return
        day=now.date().isoformat()
        deadline=cutoff(now)
        state=load()
        if state.get("night")!=day:
            state={"night":day,"runs":[],"status":"Starting"}
        if state.get("status") in {"complete","blocked","permanent"}:
            return
        signal.signal(signal.SIGTERM,lambda *_:STOP.set())
        signal.signal(signal.SIGINT,lambda *_:STOP.set())
        power=subprocess.Popen(["/usr/bin/caffeinate","-i","-w",str(os.getpid())])
        try:
            while True:
                if STOP.is_set() or PAUSE.exists() or clock()>=deadline-timedelta(minutes=2):
                    break
                if retry:=state.get("retry_at"):
                    remaining=(datetime.fromisoformat(retry)-clock()).total_seconds()
                    if remaining>0:
                        STOP.wait(min(1,remaining))
                        continue
                    state.pop("retry_at",None)
                state["status"]="Running"
                save(state)
                row=attempt(state,deadline)
                result=row["result"]
                state["runs"].append(row)
                state["status"]=result
                if result=="quota":
                    state["retry_at"]=row["retry_at"]
                elif result=="error":
                    state["error_streak"]=state.get("error_streak",0)+1
                    if state["error_streak"]>=2:
                        state["status"]="permanent"
                    else:
                        state["retry_at"]=(clock()+timedelta(minutes=15)).isoformat()
                if result!="error":
                    state.pop("error_streak",None)
                save(state)
                report(state)
                if state["status"] in {"permanent","complete","blocked"}:
                    break
        except Exception as exc:
            state["status"]="permanent"
            now=clock().isoformat()
            state["runs"].append(dict(started=now,ended=now,result="permanent",
                                      log=".overnight/scheduler-error.log",failure=str(exc)))
            print(str(exc),file=sys.stderr,flush=True)
        finally:
            if power.poll() is None:
                power.terminate()
                power.wait(timeout=5)
            if not in_window(clock()) or clock()>=deadline-timedelta(minutes=2):
                state["status"]="Window closed"
            elif PAUSE.exists() or STOP.is_set():
                state["status"]="Paused"
            save(state)
            report(state)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("run","start","pause","stop","status","uninstall","report","check"))
    action=parser.parse_args().action
    BASE.mkdir(mode=0o700,exist_ok=True)
    target=f"gui/{os.getuid()}"
    if action=="run":
        serve()
    elif action in ("pause","stop"):
        PAUSE.touch(exist_ok=True)
        subprocess.run(["/bin/launchctl","kill","SIGTERM",f"{target}/{LABEL}"],capture_output=True)
        print("Overnight development paused. Run start to re-arm it.")
    elif action=="start":
        with (BASE/"lock").open("a") as lock:
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                print("Supervisor is already running or finishing a checkpoint.")
                return
            state=load()
            if state.get("status") in {"blocked","permanent"}:
                state["status"]="Re-armed by user"
                state.pop("error_streak",None)
                save(state)
            if PAUSE.exists():
                PAUSE.unlink()
        subprocess.run(["/bin/launchctl","kickstart",f"{target}/{LABEL}"],check=True)
        print("Armed. Work is gated to 00:00–07:00 IST.")
    elif action=="status":
        print(f"IST: {clock().isoformat(timespec='seconds')}; in window: {in_window(clock())}; paused: {PAUSE.exists()}",flush=True)
        state=load()
        print(f"State: {state.get('status','No sessions yet')}; slices: {len(state.get('runs',[]))}",flush=True)
        subprocess.run(["/bin/launchctl","print",f"{target}/{LABEL}"],check=False)
    elif action=="report":
        report(load())
    elif action=="uninstall":
        PAUSE.touch(exist_ok=True)
        subprocess.run(["/bin/launchctl","bootout",f"{target}/{LABEL}"],check=False)
        plist=Path.home()/"Library/LaunchAgents"/f"{LABEL}.plist"
        if plist.exists():
            plist.rename(BASE/f"uninstalled-{clock().strftime('%Y%m%d-%H%M%S')}.plist")
        print("Uninstalled the scheduler. Logs, reports and checkpoints were retained.")
    else:
        print(f"Gate: {clock().isoformat(timespec='seconds')} ({'open' if in_window(clock()) else 'closed'})")
        print(f"CLI: {CLI}")
        for name in ("AGENTS.md","PROJECT_CONTEXT.md","DEVELOPMENT_PROGRESS.md","ROADMAP.md"):
            if not (ROOT/name).is_file():
                raise FileNotFoundError(name)
        if not CLI.is_file():
            raise FileNotFoundError(CLI)
        print("Startup files present. No development request made.")


if __name__=="__main__":
    main()
