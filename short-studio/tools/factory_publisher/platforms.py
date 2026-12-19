"""Official platform adapters. Provider diagnostics and bearer URLs stay private."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import keychain

GOOGLE = "https://www.googleapis.com/youtube/v3"
TOKEN = "https://oauth2.googleapis.com/token"
IG_METRICS = {"views": "views", "shares": "shares", "ig_reels_video_view_total_time": "watch_ms",
              "ig_reels_avg_watch_time": "average_watch_ms"}
YT_METRICS = {"shares": "shares", "estimatedMinutesWatched": "watch_minutes",
              "averageViewPercentage": "average_view_percent"}
HOSTS = {"www.googleapis.com", "youtube.googleapis.com", "youtubeanalytics.googleapis.com",
         "oauth2.googleapis.com", "graph.facebook.com", "rupload.facebook.com"}


class RemoteError(ValueError):
    def __init__(self, message, *, retry=False, ambiguous=False, wait=0, status=0, diagnostic=None):
        super().__init__(message)
        self.diagnostic = diagnostic
        self.retry, self.ambiguous, self.wait, self.status = retry, ambiguous, wait, status


class Pending(RemoteError):
    def __init__(self, message, wait=45):
        super().__init__(message, retry=True, wait=wait)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def checked_url(url, hosts=HOSTS):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.hostname not in hosts or parsed.port not in (None, 443)
            or parsed.username or parsed.password or parsed.fragment):
        raise RemoteError("Platform returned an unexpected HTTPS destination")
    return url


def bearer(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._~+/|\-]+=*", value):
        raise RemoteError("Authorization token is malformed. Reconnect the account.", status=401)
    return value


def meta_text(value, *secrets):
    if not isinstance(value, str):
        return ""
    for secret in secrets:
        if secret:
            value = value.replace(secret, "[redacted]")
    value = re.sub(r"https?://[^\s<>]+", "[URL redacted]", value)
    value = re.sub(r"(?i)(?:bearer|oauth)\s+[\w./+~=-]+", "[redacted]", value)
    value = re.sub(r"(?i)(access_token|input_token|client_secret|app_secret)\s*[:=]\s*[^\s,;]+",
                   r"\1=[redacted]", value)
    value = re.sub(r"[A-Za-z0-9_+~=/.-]{28,}", "[redacted]", value)
    return " ".join(value.split())[:700]


def transport(method, url, *, token=None, fields=None, payload=None, body=None, headers=None, accepted=(200, 201)):
    req_headers = {"Accept": "application/json", "User-Agent": "AI-Video-Factory-Publisher/1.0", **(headers or {})}
    if token is not None:
        req_headers["Authorization"] = "Bearer " + bearer(token)
    if fields is not None:
        body = urlencode(fields).encode()
        req_headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif payload is not None:
        body = json.dumps(payload).encode()
        req_headers["Content-Type"] = "application/json"
    request = Request(checked_url(url), data=body, headers=req_headers, method=method)
    try:
        response = build_opener(NoRedirect()).open(request, timeout=35)
    except HTTPError as error:
        response = error
    except (URLError, OSError, HTTPException):
        raise RemoteError("Platform connection interrupted. Reconcile any upload already started.",
                          retry=True, ambiguous=True) from None
    try:
        with closing(response):
            status, response_headers = response.code, response.headers
            data = response.read(1_000_001)
    except (OSError, HTTPException):
        raise RemoteError("Platform response interrupted. Reconcile any upload already started.",
                          retry=True, ambiguous=True) from None
    if len(data) > 1_000_000:
        raise RemoteError("Oversized platform response; check the platform before retrying", ambiguous=True)
    try:
        content = json.loads(data) if data else {}
    except (UnicodeError, ValueError):
        content = {}
    if not isinstance(content, dict):
        content = {}
    error = content.get("error")
    detail = error if isinstance(error, dict) else {}
    entries = detail.get("errors")
    reasons = [row.get("reason") for row in entries if isinstance(row, dict)] if isinstance(entries, list) else []
    code = detail.get("code")
    diagnostic = None
    if urlsplit(url).hostname in {"graph.facebook.com", "rupload.facebook.com"}:
        diagnostic = {"http": status, "method": method, "edge": urlsplit(url).path}
        for key in ("code", "error_subcode", "is_transient"):
            if type(detail.get(key)) in (int, bool):
                diagnostic[key] = detail[key]
        authorization = req_headers.get("Authorization", "").partition(" ")[2]
        for key in ("message", "error_user_msg", "error_user_title", "type", "fbtrace_id"):
            if detail.get(key):
                diagnostic[key] = meta_text(detail[key], token, authorization)
        if not detail and content.get("debug_info"):
            debug = content["debug_info"]
            if isinstance(debug, dict):
                for key in ("message", "type"):
                    if key in debug:
                        diagnostic[key] = meta_text(debug[key], token, authorization)
                for key in ("code", "error_subcode"):
                    if type(debug.get(key)) is int:
                        diagnostic[key] = debug[key]
    if status not in accepted or error or content.get("success") is False:
        if status == 401 or code == 190 or error in ("invalid_grant", "invalid_client"):
            raise RemoteError("Authorization expired or revoked. Reconnect the same account.", status=401, diagnostic=diagnostic)
        if status == 429 or code in (4, 17, 32, 613, 80004) or any(
                reason in ("quotaExceeded", "rateLimitExceeded", "userRateLimitExceeded", "uploadLimitExceeded")
                for reason in reasons):
            delay = response_headers.get("Retry-After", "")
            retry = min(86400, max(60, int(delay))) if delay.isascii() and delay.isdecimal() else 900
            raise RemoteError("Platform quota or rate limit. Wait for allowance to recover.",
                              retry=True, wait=retry, status=429, diagnostic=diagnostic)
        if status >= 500:
            raise RemoteError(f"Platform temporarily unavailable (HTTP {status})",
                              retry=True, ambiguous=True, status=status, diagnostic=diagnostic)
        msg = "Check app permissions, account role, API version and media eligibility"
        suffix = f", platform code {code}" if type(code) is int else ""
        if diagnostic:
            subcode = diagnostic.get("error_subcode")
            if subcode is not None:
                suffix += f", subcode {subcode}"
            msg = diagnostic.get("error_user_msg") or diagnostic.get("message") or msg
        raise RemoteError(f"Platform rejected the request (HTTP {status}{suffix}). {msg}",
                          status=status, diagnostic=diagnostic,
                          retry=method == "GET" and detail.get("is_transient") is True)
    return content, response_headers, status


def query(url, **params):
    return url + "?" + urlencode(params)


def require_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
        raise RemoteError("Platform did not return a valid media or account ID", ambiguous=True)
    return value


def numeric(value):
    return value if type(value) in (int, float) else int(value) if isinstance(value, str) and value.isascii() and value.isdecimal() else None


class YouTube:
    name = "youtube"

    def __init__(self, transport_fn=transport, credentials=None):
        self.request = transport_fn
        self.credentials = credentials if credentials is not None else keychain.get(self.name)
        self._token = None

    def token(self):
        if self._token is None:
            c = self.credentials
            self._token = self.request("POST", TOKEN, fields={"client_id": c["client_id"],
                "client_secret": c.get("client_secret", ""), "refresh_token": c["refresh_token"],
                "grant_type": "refresh_token"})[0].get("access_token")
        if not self._token:
            raise RemoteError("YouTube authorization did not return a token. Reconnect.", status=401)
        return self._token

    def account(self):
        result = self.request("GET", query(GOOGLE + "/channels", part="snippet", mine="true", maxResults=10),
                              token=self.token())[0].get("items", [])
        if len(result) != 1:
            raise ValueError("YouTube authorization must identify exactly one channel")
        return require_id(result[0]["id"]), result[0]["snippet"]["title"]

    def finish(self, job, update):
        ref = job["remote_id"]
        result = self.request("GET", query(GOOGLE + "/videos", part="snippet,status,contentDetails",
                              id=ref), token=self.token())[0].get("items", [])
        if not result:
            raise Pending("Upload ID received. Waiting for YouTube to expose it.")
        info = result[0]
        if info["snippet"]["channelId"] != job["account_id"]:
            raise RemoteError("YouTube upload belongs to a different channel. Manual review required.", ambiguous=True)
        status = info["status"]
        if status.get("uploadStatus") in {"failed", "rejected", "deleted"}:
            raise RemoteError("YouTube rejected or removed the upload. Review YouTube Studio.")
        privacy = status.get("privacyStatus")
        if status.get("uploadStatus") != "processed" or privacy not in {"public", "private", "unlisted"}:
            raise Pending("YouTube is processing the uploaded video.")
        widened = job["meta"]["privacy"] == "private" and privacy != "private"
        update(state="needs_review" if widened else "published" if privacy == "public" else "uploaded", progress=1,
               remote_url="https://www.youtube.com/watch?v=" + ref, actual_visibility=privacy,
               error="" if privacy == job["meta"]["privacy"] else
                     "YouTube reports different visibility. Check the uploaded video and project restrictions.",
               published_at=time.time())

    def step(self, job, path, update):
        token = self.token()
        if job["remote_id"]:
            self.finish(job, update)
            return
        size = path.stat().st_size
        session = job["resource"]
        if not session:
            meta = job["meta"]
            _, headers, _ = self.request("POST", query("https://youtube.googleapis.com/upload/youtube/v3/videos",
                uploadType="resumable", part="snippet,status"), token=token,
                headers={"X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
                payload={"snippet": {"title": meta["title"], "description": meta["description"],
                                     "tags": meta["tags"], "categoryId": "27"},
                         "status": {"privacyStatus": meta["privacy"], "selfDeclaredMadeForKids": meta["kids"],
                                    "containsSyntheticMedia": meta["synthetic"]}})
            session = checked_url(headers.get("Location", ""), {"www.googleapis.com", "youtube.googleapis.com"})
            if not urlsplit(session).path.startswith("/upload/youtube/"):
                raise RemoteError("Unexpected YouTube upload-session path")
            update(resource=session, phase="upload")
        try:
            result, headers, status = self.request("PUT", session, token=token, body=b"",
                headers={"Content-Length": "0", "Content-Range": f"bytes */{size}"}, accepted=(200, 201, 308))
            if status == 308:
                match = re.fullmatch(r"bytes=0-(\d+)", headers.get("Range", ""))
                offset = int(match[1]) + 1 if match else 0
                if not 0 <= offset < size:
                    raise RemoteError("Unexpected YouTube resume offset", ambiguous=True)
                update(progress=offset/size)
                with path.open("rb") as stream:
                    stream.seek(offset)
                    chunk = stream.read(min(8*1024*1024, size-offset))
                result, headers, status = self.request("PUT", session, token=token, body=chunk,
                    headers={"Content-Type": "video/mp4", "Content-Range": f"bytes {offset}-{offset+len(chunk)-1}/{size}"},
                    accepted=(200, 201, 308))
                if status == 308:
                    match = re.fullmatch(r"bytes=0-(\d+)", headers.get("Range", ""))
                    if not match or int(match[1])+1 <= offset:
                        raise RemoteError("YouTube did not confirm new bytes", retry=True)
                    update(state="queued", progress=min(.99, (int(match[1])+1)/size), next_at=time.time(), tries=0)
                    return
        except RemoteError as error:
            if error.status in (404, 410):
                raise RemoteError("YouTube session expired. Check Studio before attempting any replacement.",
                                  ambiguous=True) from None
            raise
        remote = require_id(result.get("id"))
        update(remote_id=remote, resource="", phase="processing", progress=1, state="queued",
               next_at=time.time()+20, tries=0)

    def metrics(self, remote_id, start):
        now = datetime.now(timezone.utc).date()
        start_date = datetime.fromtimestamp(start, timezone.utc).date()
        standard = self.request("GET", query(GOOGLE + "/videos", part="statistics", id=remote_id),
                                token=self.token())[0].get("items", [])
        stats = standard[0].get("statistics", {}) if standard else {}
        metrics = {key: numeric(stats.get(name)) for key, name in (
            ("views", "viewCount"), ("likes", "likeCount"), ("comments", "commentCount"))}
        metrics.update(dict.fromkeys(YT_METRICS.values()))
        try:
            report = self.request("GET", query("https://youtubeanalytics.googleapis.com/v2/reports",
                ids="channel==MINE", startDate=str(min(start_date, now-timedelta(days=1))), endDate=str(now),
                filters="video==" + remote_id, metrics=",".join(YT_METRICS)), token=self.token())[0]
            if report.get("rows"):
                for column, value in zip(report["columnHeaders"], report["rows"][0]):
                    if column["name"] in YT_METRICS:
                        metrics[YT_METRICS[column["name"]]] = numeric(value)
        except RemoteError as error:
            if error.status not in (400, 403):
                raise
        return metrics


class UploadStream:
    def __init__(self, stream, length, update):
        self.stream, self.length, self.update = stream, length, update
        self.sent, self.reported = 0, 0

    def read(self, amount):
        chunk = self.stream.read(amount)
        self.sent += len(chunk)
        if self.sent-self.reported >= max(1, self.length//10):
            self.reported = self.sent
            self.update(progress=.15+.5*self.sent/self.length)
        return chunk


class Instagram:
    name = "instagram"

    def __init__(self, transport_fn=transport, credentials=None):
        self.request = transport_fn
        c = credentials if credentials is not None else keychain.get(self.name)
        if not re.fullmatch(r"v\d{1,2}\.0", c["version"]):
            raise ValueError("Invalid Meta API version")
        self.version = c["version"]
        self.page = require_id(c["page"])
        self.token = bearer(c["token"])
        self.user_token = bearer(c.get("user_token") or self.token)
        self.debug_token = bearer(c["debug_token"]) if c.get("debug_token") else None

    def credential_health(self):
        identity, label = self.account()
        health = {"account_id": identity, "label": label, "checked": time.time(), "valid": True,
                  "warning": "Account reachable. Token and data-access expiry are unknown without token debugging."}
        if self.debug_token:
            result = self.request("GET", query(f"https://graph.facebook.com/{self.version}/debug_token",
                                  input_token=self.token), token=self.debug_token)[0].get("data", {})
            if type(result.get("is_valid")) is not bool:
                raise RemoteError("Meta did not return token health.")
            health.update(valid=result["is_valid"], warning="")
            warnings = []
            for key, label in (("expires_at", "Token"), ("data_access_expires_at", "Data access")):
                expiry = result.get(key)
                if type(expiry) is int and expiry >= 0:
                    health[key] = expiry
                    if expiry and expiry <= time.time() + 14*86400:
                        warnings.append(f"{label} expired or expires within 14 days.")
            health["warning"] = " ".join(warnings)
        return health

    def graph(self, method, edge, params=None, *, body=None, insights=False):
        url = f"https://graph.facebook.com/{self.version}/{edge}"
        return self.request(method, query(url, **params) if params else url,
                            token=self.user_token if insights else self.token, payload=body)[0]

    def account(self):
        data = self.graph("GET", self.page, {"fields": "instagram_business_account{id,username}"})
        profile = data.get("instagram_business_account")
        if not profile or not profile.get("username"):
            raise ValueError("This Page has no accessible professional Instagram account")
        return require_id(profile["id"]), "@" + profile["username"]

    def finish(self, job, update):
        remote = require_id(job["remote_id"])
        status = self.graph("GET", remote, {"fields": "id,permalink,media_product_type"})
        link = status.get("permalink")
        if not link:
            raise Pending("Instagram posted the container. Waiting for a permalink.")
        checked_url(link, {"www.instagram.com", "instagram.com"})
        if status.get("id") != remote or status.get("media_product_type") != "REELS":
            raise RemoteError("Instagram did not confirm the expected media ID as a Reel", ambiguous=True)
        update(state="published", phase="published", progress=1, remote_url=link, actual_visibility="account settings",
               published_at=time.time(), error="")

    def step(self, job, path, update):
        account = job["account_id"]
        container = job["resource"]
        if job["remote_id"]:
            self.finish(job, update)
            return
        if not container:
            if job["phase"]:
                raise RemoteError("Instagram container creation outcome unknown. Review before creating another.",
                                  ambiguous=True)
            update(phase="creating")
            data = self.graph("POST", f"{account}/media",
                         body={"media_type": "REELS", "upload_type": "resumable",
                               "caption": job["meta"]["caption"], "thumb_offset": job["meta"]["cover_ms"]})
            container = require_id(data.get("id"))
            update(resource=container, phase="container", progress=.1)
        if job["phase"] in ("", "container"):
            # Record intent before streaming. An uncertain response is reconciled by polling this container.
            update(phase="upload_unconfirmed", progress=.15)
            uri = f"https://rupload.facebook.com/ig-api-upload/{self.version}/{container}"
            try:
                size = path.stat().st_size
                with path.open("rb") as file:
                    body, _, _ = self.request("POST", uri, body=UploadStream(file, size, update), headers={
                        "Authorization": "OAuth " + self.token, "offset": "0",
                        "file_size": str(size), "Content-Type": "application/octet-stream",
                        "Content-Length": str(size)})
                if body.get("success") is not True:
                    raise RemoteError("Instagram did not confirm transfer. Reconcile this container.", ambiguous=True)
            except RemoteError as error:
                if error.status == 429 or error.status == 401 or (error.status == 403 and not error.ambiguous):
                    update(phase="container")
                raise
            update(phase="processing", state="queued", progress=.65, next_at=time.time()+45, tries=0)
            return
        result = self.graph("GET", container, {"fields": "status_code,status"})
        status = result.get("status_code")
        detail = meta_text(result.get("status"), self.token, self.user_token, self.debug_token)
        if status == "PUBLISHED" or job["phase"] in ("publishing", "reconciling"):
            update(phase="reconciling")
            if status != "PUBLISHED":
                if status in ("ERROR", "EXPIRED"):
                    raise RemoteError(f"Instagram container {status.lower()} after publish attempt. Review manually.",
                                      ambiguous=True)
                raise Pending("Instagram publish outcome is uncertain. Checking the same container.")
            candidates = self.graph("GET", f"{account}/media",
                {"fields": "id,caption,timestamp,media_product_type", "limit": 15}).get("data", [])
            matches = []
            for item in candidates:
                try:
                    timestamp = datetime.fromisoformat(item["timestamp"]).timestamp()
                except (TypeError, ValueError, KeyError):
                    continue
                if (item.get("media_product_type") == "REELS" and item.get("caption", "") == job["meta"]["caption"]
                        and timestamp >= (job["publish_started"] or job.get("created", time.time()))-2):
                    matches.append(item)
            if len(matches) != 1:
                raise Pending("Container published. Waiting for an unambiguous matching Reel.")
            remote = require_id(matches[0].get("id"))
        else:
            if status == "IN_PROGRESS":
                raise Pending(
                    "Meta reports IN_PROGRESS. Upload receipt is unconfirmed; checking the same container."
                    if job["phase"] == "upload_unconfirmed" or job.get("progress", 0) < .65 else
                    "Meta confirmed upload and is still processing the video.", wait=60)
            if status != "FINISHED":
                raise RemoteError(f"Instagram container is {status if status in ('ERROR', 'EXPIRED') else 'not ready'}. "
                                  f"Container {container}. {detail}", ambiguous=True)
            update(phase="publishing", publish_started=time.time(), progress=.85)
            try:
                remote = require_id(self.graph("POST", f"{account}/media_publish",
                                               body={"creation_id": container}).get("id"))
            except RemoteError as error:
                # Known rejections may safely retry this container. Ambiguous outcomes never publish again.
                if (error.diagnostic or {}).get("error_subcode") == 2207027:
                    update(phase="processing")
                    error.retry, error.wait = True, 60
                elif error.status in (401, 403, 429) and not error.ambiguous:
                    update(phase="processing")
                raise
        update(remote_id=remote, phase="confirming", state="queued", progress=1,
               next_at=time.time()+20, tries=0)

    def metrics(self, remote_id, start):
        data = self.graph("GET", remote_id, {"fields": "like_count,comments_count"})
        metrics = {"likes": numeric(data.get("like_count")), "comments": numeric(data.get("comments_count")),
                   "average_view_percent": None, **dict.fromkeys(IG_METRICS.values())}
        try:
            insight = self.graph("GET", f"{remote_id}/insights", {"metric": ",".join(IG_METRICS)}, insights=True)
            for row in insight.get("data", []):
                values = row.get("values") or []
                value = values[-1].get("value") if values else row.get("total_value", {}).get("value")
                if row.get("name") in IG_METRICS:
                    metrics[IG_METRICS[row["name"]]] = numeric(value)
        except RemoteError as error:
            if error.status not in (400, 403):
                raise
        return metrics


ADAPTERS = {"youtube": YouTube, "instagram": Instagram}
