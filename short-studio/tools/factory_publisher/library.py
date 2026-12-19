"""Read-only discovery and media eligibility for completed factory artifacts."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import subprocess

FINAL = re.compile(r"(?:.+-motion(?:-v\d+)?|.+-final|.+-shorts?)\.mp4$", re.I)
NONFINAL = re.compile(r"(?:^|[-_])(?:preview|proof|stills?|plate|partial|visuals|candidate|test)(?:[-_.]|$)", re.I)
STOP = set("this that have from with what when where which why would could into about after before your more there "
           "their these through just some than then they them does were will only very video short".split())


def read(path, default=None):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def document(path):
    value = read(path)
    return value if isinstance(value, dict) else {}


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def candidates(root):
    jobs = root / "factory/jobs"
    for state_path in jobs.glob("job-*/state.json"):
        state = document(state_path)
        folder = state_path.parent
        published = state.get("output") if state.get("status") == "complete" else None
        if isinstance(published, str) and Path(published).name == published and FINAL.fullmatch(published):
            yield folder / published, folder, "production"
        for timeline in folder.glob("*.timeline.json"):
            name = timeline.name.removesuffix(".timeline.json") + ".mp4"
            if name != published and FINAL.fullmatch(name) and not NONFINAL.search(name):
                yield folder / name, folder, "archive"
    for base in (root / ".scratch", root / "archives", root / "exports", root / "episodes"):
        if not base.is_dir():
            continue
        for timeline in base.rglob("*.timeline.json"):
            name = timeline.name.removesuffix(".timeline.json") + ".mp4"
            if not FINAL.fullmatch(name) or NONFINAL.search(name) or not (timeline.parent / "qa.json").is_file():
                continue
            yield timeline.parent / name, timeline.parent, "experimental" if base.name == ".scratch" else "archive"
    for folder in (root / "episodes").glob("*"):
        if (folder / "episode.json").is_file():
            for path in folder.glob(f"{folder.name}-motion*.mp4"):
                if FINAL.fullmatch(path.name) and not NONFINAL.search(path.name):
                    yield path, folder, "archive"


def describe(path, folder, category):
    timeline = document(path.with_suffix(".timeline.json")) or document(folder / "timeline.json") or document(folder / "episode.json")
    request = document(folder / "request.json")
    plan = document(folder / "plan.json")
    title = request.get("topic") or plan.get("title") or timeline.get("topic") or timeline.get("title")
    if isinstance(title, list):
        title = " ".join(map(str, title))
    if not isinstance(title, str) or not title.strip():
        title = path.stem.replace("-motion", "").replace("-", " ").capitalize()
    raw = [s.get("line", "") for s in (timeline.get("shots") or []) if isinstance(s, dict)]
    if not any(raw):
        raw = [s.get("narration", "") for s in (plan.get("scenes") or []) if isinstance(s, dict)]
    return title, " ".join(str(line).strip() for line in raw).strip(), category


def metadata(title, narration, duration):
    opening = re.split(r"(?<=[.!?])\s+", narration.strip())[0][:280].strip()
    terms = dict.fromkeys(re.findall(r"[A-Za-z][A-Za-z0-9]{3,}", title.lower()))
    tags = ["#" + term for term in terms if term not in STOP][:3]
    description = opening if opening.casefold() != title.casefold() else ""
    caption = "\n\n".join(part for part in (title, description, " ".join(tags)) if part)
    return {"title": title[:100], "description": description, "caption": caption[:2200],
            "tags": [tag[1:] for tag in tags], "privacy": "private", "kids": None, "synthetic": None,
            "cover_ms": min(1000, int(duration * 500))}


def probe(path):
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                           capture_output=True, check=True, timeout=20)
    return json.loads(probe.stdout)


def inspect(path):
    info = probe(path)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), {})
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), {})
    duration = float(info["format"]["duration"])
    width, height = video.get("width", 0), video.get("height", 0)
    if not video or not audio or not 0 < duration <= 600:
        return {"duration": duration, "width": width, "height": height, "eligible": [],
                "error": "Requires playable video and audio within the local 10-minute inspection limit"}
    decode = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "1", "-i", str(path),
                             "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    if decode.returncode:
        return {"duration": duration, "width": width, "height": height, "eligible": [], "error": "Full decode failed"}
    try:
        frames, interval = map(int, video["avg_frame_rate"].split("/"))
        fps = frames / interval
    except (KeyError, ValueError, ZeroDivisionError):
        fps = 0
    eligible = []
    if 0 < width <= height and duration <= 180:
        eligible.append("youtube")
    if (3 <= duration <= 180 and 0 < width <= min(height, 1920) and 23 <= fps <= 60
            and path.stat().st_size <= 300_000_000 and width / height >= .5
            and video["codec_name"] in {"h264", "hevc"}
            and video.get("field_order") in (None, "unknown", "progressive")
            and int(video.get("bit_rate") or 0) <= 25_000_000
            and video.get("pix_fmt") == "yuv420p"):
        eligible.append("instagram")
    return {"duration": duration, "width": width, "height": height, "eligible": eligible,
            "error": "" if eligible else "Outside this publisher's short-form media profile"}


def compatible_reel(path):
    try:
        streams = probe(path)["streams"]
        video = [row for row in streams if row["codec_type"] == "video"]
        audio = [row for row in streams if row["codec_type"] == "audio"]
        if len(video) != 1 or len(audio) != 1:
            return False
        required_video = {"codec_name": "h264", "profile": "Main", "level": 31, "width": 720,
                          "height": 1280, "pix_fmt": "yuv420p", "avg_frame_rate": "30/1",
                          "sample_aspect_ratio": "1:1"}
        required_audio = {"codec_name": "aac", "profile": "LC", "sample_rate": "48000", "channels": 2}
        return all(video[0].get(k) == v for k, v in required_video.items()) and all(
            audio[0].get(k) == v for k, v in required_audio.items())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return False


def reel_delivery(path, cache, identity):
    """Match the previously accepted 720p Main-profile delivery file."""
    cache.mkdir(mode=0o700, exist_ok=True)
    target = cache / f"{identity}-reel-compatible.mp4"
    if target.is_file() and compatible_reel(target):
        return target
    if shutil.disk_usage(cache).free < 10 * 1024**3:
        raise ValueError("At least 10 GiB free is required for delivery packaging")
    with tempfile.TemporaryDirectory(dir=cache) as temporary:
        staging = Path(temporary) / "reel.mp4"
        command = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "1", "-i", str(path),
                   "-map", "0:v:0", "-map", "0:a:0", "-vf",
                   "scale=720:1280:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=720:1280:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30",
                   "-c:v", "libx264", "-threads", "2", "-profile:v", "main", "-level:v", "3.1",
                   "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "20", "-x264-params", "open-gop=0",
                   "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
                   "-movflags", "+faststart", "-avoid_negative_ts", "make_zero", "-use_editlist", "0", str(staging)]
        import sys
        watchdog = Path(__file__).resolve().parents[3] / "blackhole-short/watch.py"
        subprocess.run([sys.executable, str(watchdog), *command], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=240, check=True)
        if not compatible_reel(staging) or "instagram" not in inspect(staging)["eligible"]:
            raise ValueError("Instagram delivery copy failed media checks")
        staging.replace(target)
    return target
