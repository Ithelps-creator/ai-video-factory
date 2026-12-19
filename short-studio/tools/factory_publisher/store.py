"""Durable per-video/per-platform publishing queue and discovery."""
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import threading
import time
from zoneinfo import ZoneInfo

from . import library
from .platforms import ADAPTERS, RemoteError, Pending, require_id

PLATFORMS = tuple(ADAPTERS)
INDIA = ZoneInfo("Asia/Kolkata")
MAX_RETRIES = 6
SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS videos (
 id TEXT PRIMARY KEY, path TEXT NOT NULL, title TEXT NOT NULL, narration TEXT NOT NULL,
 category TEXT NOT NULL, info TEXT NOT NULL, meta TEXT NOT NULL, found REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS files (
 path TEXT PRIMARY KEY, stamp TEXT NOT NULL, video_id TEXT
);
CREATE TABLE IF NOT EXISTS accounts (
 platform TEXT PRIMARY KEY, id TEXT NOT NULL, label TEXT NOT NULL, checked REAL NOT NULL,
 status TEXT NOT NULL DEFAULT 'connected'
);
CREATE TABLE IF NOT EXISTS jobs (
 video_id TEXT NOT NULL, platform TEXT NOT NULL, account_id TEXT NOT NULL, account_label TEXT NOT NULL,
 meta TEXT NOT NULL, created REAL NOT NULL, next_at REAL NOT NULL, scheduled INTEGER NOT NULL,
 state TEXT NOT NULL DEFAULT 'queued', phase TEXT NOT NULL DEFAULT '', tries INTEGER NOT NULL DEFAULT 0,
 progress REAL NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '', resource TEXT NOT NULL DEFAULT '',
 remote_id TEXT NOT NULL DEFAULT '', remote_url TEXT NOT NULL DEFAULT '',
 actual_visibility TEXT NOT NULL DEFAULT '', published_at REAL NOT NULL DEFAULT 0,
 publish_started REAL NOT NULL DEFAULT 0, PRIMARY KEY(video_id, platform)
);
CREATE TABLE IF NOT EXISTS snapshots (
 video_id TEXT NOT NULL, platform TEXT NOT NULL, measured_at REAL NOT NULL, metrics TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS diagnostics (
 video_id TEXT NOT NULL, platform TEXT NOT NULL, recorded REAL NOT NULL, phase TEXT NOT NULL,
 detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
 key TEXT PRIMARY KEY, value TEXT NOT NULL
);
"""


def encode(obj):
    return json.dumps(obj, ensure_ascii=False)


def when(value, now):
    if not value:
        return now, 0
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is not None:
        raise ValueError("Enter a local time in Asia/Kolkata")
    epoch = stamp.replace(tzinfo=INDIA).timestamp()
    if epoch <= now:
        raise ValueError("Scheduled time must be in the future")
    return epoch, 1


def clean_meta(body, duration):
    limits = {"title": 100, "description": 5000, "caption": 2200}
    result = {}
    for name, limit in limits.items():
        value = body.get(name, "")
        if not isinstance(value, str) or len(value) > limit or "\0" in value:
            raise ValueError(f"Invalid {name}; maximum {limit} characters")
        result[name] = value.strip()
    if not result["title"] or not result["caption"]:
        raise ValueError("A title and Instagram caption are required")
    if "<" in result["title"] or ">" in result["title"] or "<" in result["description"] or ">" in result["description"]:
        raise ValueError("YouTube title and description cannot contain angle brackets")
    tags = body.get("tags", [])
    if not isinstance(tags, list) or len(tags) > 10 or any(not isinstance(tag, str) or not 1 <= len(tag) <= 30 for tag in tags):
        raise ValueError("Use up to ten short tags")
    result["tags"] = list(dict.fromkeys(tags))
    result["privacy"] = body.get("privacy", "private")
    if result["privacy"] not in {"private", "unlisted", "public"}:
        raise ValueError("Invalid YouTube visibility")
    for name in ("kids", "synthetic"):
        value = body.get(name)
        if value is not None and type(value) is not bool:
            raise ValueError("Select the audience and synthetic media setting")
        result[name] = value
    cover = body.get("cover_ms", 0)
    if type(cover) is not int or not 0 <= cover < duration * 1000:
        raise ValueError("Cover timestamp must fall inside the video")
    result["cover_ms"] = cover
    return result


class Store:
    def __init__(self, root, database=None, adapters=None):
        self.root = root.resolve()
        self.database = database or self.root / ".publisher" / "queue.sqlite3"
        self.database.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
        self.adapters = adapters if adapters is not None else ADAPTERS
        self.scan_lock = threading.Lock()
        self.analytics_lock = threading.Lock()
        self.last_scan = 0
        self.scan_message = ""
        with self.db() as connection:
            connection.executescript(SCHEMA)
        os.chmod(self.database, 0o600)

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.database, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def discover(self):
        """Hash once per unchanged file and decode serially, with bounded subprocesses."""
        with self.scan_lock:
            inspected = 0
            for path, folder, category in library.candidates(self.root):
                try:
                    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(self.root):
                        continue
                    stat = path.stat()
                    stamp = f"{stat.st_dev}:{stat.st_ino}:{stat.st_size}:{stat.st_mtime_ns}"
                except OSError:
                    continue
                key = str(path.resolve())
                with self.db() as db:
                    old = db.execute("SELECT stamp FROM files WHERE path=?", (key,)).fetchone()
                if old and old["stamp"] == stamp:
                    continue
                try:
                    video_id = library.fingerprint(path)
                except OSError:
                    continue
                with self.db() as db:
                    known = db.execute("SELECT * FROM videos WHERE id=?", (video_id,)).fetchone()
                if known:
                    info = json.loads(known["info"])
                else:
                    try:
                        info = library.inspect(path)
                    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
                        info = {"duration": 0, "width": 0, "height": 0, "eligible": [],
                                "error": "Unable to inspect the media file"}
                try:
                    end = path.stat()
                except OSError:
                    continue
                if (end.st_size, end.st_mtime_ns) != (stat.st_size, stat.st_mtime_ns):
                    continue
                title, spoken, category = library.describe(path, folder, category)
                with self.db() as db:
                    if not known:
                        db.execute("INSERT OR IGNORE INTO videos VALUES (?,?,?,?,?,?,?,?)",
                                   (video_id, key, title, spoken, category, encode(info),
                                    encode(library.metadata(title, spoken, info["duration"])), time.time()))
                    elif (category == "production" and known["category"] != "production") or not Path(known["path"]).is_file():
                        db.execute("UPDATE videos SET path=?,category=? WHERE id=?", (key, category, video_id))
                    db.execute("INSERT OR REPLACE INTO files VALUES (?,?,?)", (key, stamp, video_id))
                inspected += 1
            self.last_scan = time.time()
            self.scan_message = ""
            return inspected

    def record_account(self, platform, account, label):
        if platform not in PLATFORMS:
            raise ValueError("Unknown platform")
        require_id(account)
        with self.db() as db:
            db.execute("INSERT OR REPLACE INTO accounts VALUES (?,?,?,?,?)",
                       (platform, account, label, time.time(), "connected"))

    def video(self, video_id):
        with self.db() as db:
            row = db.execute("SELECT * FROM videos WHERE id=?", (video_id,)).fetchone()
        if row is None:
            raise ValueError("Video not found")
        result = dict(row)
        for key in ("info", "meta"):
            result[key] = json.loads(result[key])
        return result

    def preview(self, video_id):
        path = Path(self.video(video_id)["path"])
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(self.root):
            raise ValueError("Export is unavailable")
        return path

    def catalog(self):
        with self.db() as db:
            videos = [dict(row) for row in db.execute("SELECT id,path,title,category,info,meta,narration FROM videos ORDER BY found DESC")]
            accounts = [dict(row) for row in db.execute("SELECT * FROM accounts ORDER BY platform")]
            jobs = [dict(row) for row in db.execute(
                """SELECT video_id,platform,account_id,account_label,created,next_at,scheduled,state,
                   phase,tries,progress,error,remote_id,remote_url,actual_visibility,published_at
                   FROM jobs ORDER BY created DESC""")]
            health = db.execute("SELECT value FROM settings WHERE key='instagram_health'").fetchone()
            for account in accounts:
                if account["platform"] == "instagram" and health:
                    value = json.loads(health["value"])
                    if value.get("account_id") in (None, account["id"]):
                        account["health"] = value
            for job in jobs:
                rows = db.execute("SELECT measured_at,metrics FROM snapshots WHERE video_id=? AND platform=? "
                                  "ORDER BY measured_at DESC LIMIT 30", (job["video_id"], job["platform"]))
                job["history"] = [{"at": row["measured_at"], **json.loads(row["metrics"])} for row in rows]
            for video in videos:
                video["info"], video["meta"] = json.loads(video["info"]), json.loads(video["meta"])
                if not Path(video.pop("path")).is_file():
                    video["info"].update(eligible=[], error="Export file moved or is unavailable")
            return {"videos": videos, "jobs": jobs, "accounts": accounts,
                    "scheduling": self._scheduling(db), "last_scan": self.last_scan, "discovery_error": self.scan_message}

    def edit(self, video_id, data):
        video = self.video(video_id)
        meta = clean_meta(data, video["info"]["duration"])
        with self.db() as db:
            db.execute("UPDATE videos SET meta=? WHERE id=?", (encode(meta), video_id))

    @staticmethod
    def _scheduling(db):
        row = db.execute("SELECT value FROM settings WHERE key='scheduling'").fetchone()
        return bool(row and row["value"] == "1")

    def schedule_policy(self, enabled):
        if type(enabled) is not bool:
            raise ValueError("Invalid scheduling policy")
        with self.db() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES ('scheduling',?)", ("1" if enabled else "0",))

    def approve(self, ids, platforms, *, confirmations, scheduled_for=None):
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 30 or len(set(ids)) != len(ids)
                or not isinstance(platforms, list) or not platforms or set(platforms) - set(PLATFORMS)
                or len(set(platforms)) != len(platforms)):
            raise ValueError("Select videos and valid platforms")
        if not isinstance(confirmations, dict) or confirmations.get("approved") is not True:
            raise ValueError("Explicit publication approval is required")
        now = time.time()
        due, scheduled = when(scheduled_for, now)
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if scheduled and not self._scheduling(db):
                raise ValueError("Scheduled publishing is disabled. Enable it explicitly first.")
            rows = []
            for video_id in ids:
                video = self.video(video_id)
                if video["category"] != "production" and confirmations.get("archive") is not True:
                    raise ValueError("Explicit archive or experimental export approval is required")
                meta = clean_meta(video["meta"], video["info"]["duration"])
                for platform in platforms:
                    if db.execute("SELECT 1 FROM jobs WHERE video_id=? AND platform=?", (video_id, platform)).fetchone():
                        continue
                    profile = db.execute("SELECT * FROM accounts WHERE platform=?", (platform,)).fetchone()
                    if not profile or profile["status"] != "connected" or confirmations.get(platform) != profile["id"]:
                        raise ValueError(f"Connect and confirm the exact {platform} destination")
                    if platform not in video["info"]["eligible"]:
                        raise ValueError(f"{video['title']} failed the {platform} media checks")
                    if platform == "youtube" and (meta["kids"] is None or meta["synthetic"] is None):
                        raise ValueError("Review audience and synthetic-media disclosure in metadata")
                    if (platform == "instagram" or meta["privacy"] != "private") and confirmations.get("visible") is not True:
                        raise ValueError("Explicit approval is required to share outside private YouTube")
                    rows.append((video_id, platform, profile["id"], profile["label"], encode(meta), now, due, scheduled))
            if not rows:
                raise ValueError("Every selected export already has a job on its selected platforms. Use the queue to reconcile.")
            db.executemany("""INSERT INTO jobs(video_id,platform,account_id,account_label,meta,created,next_at,scheduled)
                           VALUES(?,?,?,?,?,?,?,?)""", rows)
        return len(rows)

    def recover(self):
        with self.db() as db:
            db.execute("UPDATE jobs SET state='queued',error='Interrupted. Resuming from saved platform state.' "
                       "WHERE state='running'")

    def retry(self, video_id, platform):
        with self.db() as db:
            updated = db.execute("""UPDATE jobs SET state='queued',tries=0,error='',next_at=?
              WHERE video_id=? AND platform=? AND state IN ('failed','needs_review','auth')""",
                                 (time.time(), video_id, platform))
            if updated.rowcount != 1:
                raise ValueError("Only stopped jobs can be retried or reconciled")

    def cancel(self, video_id, platform):
        with self.db() as db:
            updated = db.execute("""DELETE FROM jobs WHERE video_id=? AND platform=? AND state='queued'
                                  AND resource='' AND remote_id='' AND phase='' AND tries=0""",
                                 (video_id, platform))
            if updated.rowcount != 1:
                raise ValueError("Only a queued item that has never started can be withdrawn")

    def _attached(self, job, adapter):
        profile = adapter.account()
        if profile[0] != job["account_id"]:
            raise RemoteError("Connected account differs from the approved destination. Reconnect the original account.",
                              status=401)
        with self.db() as db:
            saved = db.execute("SELECT id FROM accounts WHERE platform=?", (job["platform"],)).fetchone()
            if not saved or saved["id"] != job["account_id"]:
                raise RemoteError("The approved account is no longer connected.", status=401)
            db.execute("UPDATE accounts SET label=?,checked=?,status='connected' WHERE platform=? AND id=?",
                       (profile[1], time.time(), job["platform"], job["account_id"]))

    def _diagnostic(self, job, detail):
        with self.db() as db:
            db.execute("INSERT INTO diagnostics VALUES(?,?,?,?,?)",
                       (job["video_id"], job["platform"], time.time(), job["phase"], encode(detail)))

    def instagram_health(self):
        try:
            health = self.adapters["instagram"]().credential_health()
        except (ValueError, OSError) as error:
            health = {"checked": time.time(), "valid": None,
                      "warning": str(error) if isinstance(error, RemoteError) else
                      "Instagram Keychain credential unavailable."}
        with self.db() as db:
            db.execute("INSERT INTO settings VALUES('instagram_health',?) ON CONFLICT(key) "
                       "DO UPDATE SET value=excluded.value", (encode(health),))
        return health

    def tick(self, *, instagram_container=None):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if instagram_container:
                row = db.execute("""SELECT * FROM jobs WHERE platform='instagram' AND resource=?
                                    AND phase IN ('processing','upload_unconfirmed','publishing',
                                                  'reconciling','confirming','published')
                                    AND state='queued' AND next_at<=?""",
                                 (instagram_container, time.time())).fetchone()
            else:
                row = db.execute("""SELECT * FROM jobs WHERE state='queued' AND next_at<=? AND
                                   (scheduled=0 OR ?) ORDER BY next_at LIMIT 1""",
                                 (time.time(), self._scheduling(db))).fetchone()
            if row is None:
                return False
            job = dict(row)
            db.execute("UPDATE jobs SET state='running' WHERE video_id=? AND platform=?",
                       (job["video_id"], job["platform"]))
        job["meta"] = json.loads(job["meta"])
        job["state"] = "running"

        def update(**changes):
            fields = ", ".join(f"{key}=?" for key in changes)
            with self.db() as db:
                db.execute(f"UPDATE jobs SET {fields} WHERE video_id=? AND platform=?",
                           (*changes.values(), job["video_id"], job["platform"]))
            job.update(changes)

        try:
            try:
                adapter = self.adapters[job["platform"]]()
            except ValueError:
                raise RemoteError("The publishing credential is unavailable. Reconnect the approved account.",
                                  status=401) from None
            self._attached(job, adapter)
            path = None
            instagram = job["platform"] == "instagram"
            will_upload = not job["remote_id"] and job["phase"] in ("", "container")
            if not instagram or will_upload:
                path = self.preview(job["video_id"])
                if library.fingerprint(path) != job["video_id"]:
                    raise RemoteError("Export changed since approval. Review the newly discovered version.")
                if instagram:
                    path = library.reel_delivery(path, self.database.parent / "delivery", job["video_id"])
                    self._diagnostic(job, {"delivery": path.name, "bytes": path.stat().st_size,
                                           "sha256": library.fingerprint(path)})
            adapter.step(job, path, update)
            if job["state"] == "queued":
                update(error="")
            elif job["state"] not in {"published", "uploaded", "needs_review"}:
                raise RuntimeError("Platform adapter did not checkpoint its result")
        except RemoteError as error:
            if error.diagnostic:
                self._diagnostic(job, error.diagnostic)
            tries = job["tries"] + 1
            # Processing polls are bounded independently of transient transport errors.
            maximum = (5 if job["platform"] == "instagram" else 16) if isinstance(error, Pending) else MAX_RETRIES
            if error.status == 401:
                update(state="auth", error=str(error))
                with self.db() as db:
                    db.execute("UPDATE accounts SET status='reconnect' WHERE platform=? AND id=?",
                               (job["platform"], job["account_id"]))
            elif error.retry and tries < maximum:
                update(state="queued", tries=tries, next_at=time.time()+max(error.wait, min(600, 15*2**(tries-1))),
                       error=str(error))
            else:
                update(state="needs_review" if error.ambiguous or job["phase"] == "publishing" or
                       isinstance(error, Pending) or job["phase"] in {"creating", "upload_unconfirmed", "reconciling"}
                       else "failed", tries=tries, error=str(error))
        except (OSError, KeyError, ValueError, RuntimeError, subprocess.SubprocessError):
            known = bool(job["resource"] or job["remote_id"])
            update(state="needs_review" if known else "failed",
                   error="Local file or account unavailable, or platform response unexpected. Confirm file and connection.")
        return True

    def collect_one_due_snapshot(self):
        now = time.time()
        with self.db() as db:
            row = db.execute("""SELECT j.video_id,j.platform FROM jobs j
                JOIN accounts a ON a.platform=j.platform AND a.id=j.account_id AND a.status='connected'
                LEFT JOIN settings s ON s.key=('analytics:' || j.video_id || ':' || j.platform)
                WHERE j.state IN ('published','uploaded') AND j.published_at<=?
                AND COALESCE(CAST(s.value AS REAL),0)<=? ORDER BY COALESCE(CAST(s.value AS REAL),0) LIMIT 1""",
                (now-21600, now-86400)).fetchone()
        if row:
            self.analytics(row["video_id"], row["platform"])

    def analytics(self, video_id, platform):
        with self.analytics_lock:
            with self.db() as db:
                row = db.execute("SELECT * FROM jobs WHERE video_id=? AND platform=? AND state IN ('published','uploaded')",
                                 (video_id, platform)).fetchone()
                if not row:
                    raise ValueError("Analytics require a confirmed upload")
                last = db.execute("SELECT MAX(measured_at) FROM snapshots WHERE video_id=? AND platform=?",
                                  (video_id, platform)).fetchone()[0]
                key = f"analytics:{video_id}:{platform}"
                attempted = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
                if max(last or 0, float(attempted["value"]) if attempted else 0) > time.time()-21600:
                    raise ValueError("Analytics refresh is limited to once every six hours per video and platform")
                db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, str(time.time())))
            job = dict(row)
            adapter = self.adapters[platform]()
            self._attached(job, adapter)
            metrics = adapter.metrics(job["remote_id"], job["published_at"])
            views = metrics.get("views")
            actions = [metrics[key] for key in ("likes", "comments", "shares") if metrics.get(key) is not None]
            metrics["engagement_percent"] = round(100*sum(actions)/views, 2) if views and len(actions) == 3 else None
            with self.db() as db:
                db.execute("INSERT INTO snapshots VALUES (?,?,?,?)", (video_id, platform, time.time(), encode(metrics)))
