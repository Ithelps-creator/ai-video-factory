"""One basic paid-credit operation type, with a durable conservative request cap."""
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

SERVICE = "AI Video Factory Tavily"
ACCOUNT = "local-search"
ENDPOINT = "https://api.tavily.com/search"
ROOT = Path(__file__).resolve().parents[1]


class SearchUnavailable(RuntimeError):
    pass


class SearchStopped(SearchUnavailable):
    pass


class SearchBudgetExhausted(SearchStopped):
    """Local request allowance reached. This is not an authentication failure."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def credential():
    try:
        result = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", SERVICE, "-a", ACCOUNT, "-w"],
            capture_output=True, text=True, timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        raise SearchStopped("Tavily Keychain lookup unavailable; see PROJECT_STATE.md") from None
    key = result.stdout.strip()
    if result.returncode or not re.fullmatch(r"tvly-[A-Za-z0-9_-]+", key):
        raise SearchStopped("Tavily credential missing or unavailable in macOS Keychain; see PROJECT_STATE.md")
    return key


def normalized(query):
    return " ".join(re.findall(r"[\w]+", query.casefold()))


class Tavily:
    def __init__(self, write, report, directory=None):
        self.write = write
        self.report = report
        self.directory = directory or ROOT / ".scratch" / "tavily-v5"
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.limit = int(os.environ.get("FACTORY_TAVILY_MAX_REQUESTS", "36"))
        if not 0 <= self.limit <= 36:
            raise ValueError("FACTORY_TAVILY_MAX_REQUESTS must be 0–36")
        self.cache_path = self.directory / "queries.json"
        self.ledger = self.directory / "usage.json"
        self._key = None

    def search(self, query):
        signature = normalized(query)
        if not signature:
            raise ValueError("Empty Tavily search")
        with (self.directory / "budget.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            cache = json.loads(self.cache_path.read_text()) if self.cache_path.is_file() else {}
            if signature in cache and time.time() - cache[signature]["at"] < 7 * 86400:
                self.report("tavily_cache_hit", query=query)
                return cache[signature]["hits"]
            usage = json.loads(self.ledger.read_text()) if self.ledger.is_file() else {"basic_attempts": 0}
            if usage.get("stopped_until", 0) > time.time():
                raise SearchStopped("Tavily requests paused after provider quota or rate limit response")
            if usage["basic_attempts"] >= self.limit:
                raise SearchBudgetExhausted("Tavily basic search budget exhausted")
            if self._key is None:
                self._key = credential()
            for attempt in range(2):
                if usage["basic_attempts"] >= self.limit:
                    raise SearchBudgetExhausted("Tavily basic search budget exhausted")
                usage["basic_attempts"] += 1
                self.write(self.ledger, usage)
                self.report("tavily_basic_attempt", total=usage["basic_attempts"])
                request = Request(ENDPOINT, data=json.dumps({
                    "query": query, "search_depth": "basic", "auto_parameters": False,
                    "max_results": 8, "include_answer": False, "include_raw_content": False,
                    "include_images": False,
                }).encode(), headers={"Authorization": "Bearer " + self._key, "Content-Type": "application/json"})
                try:
                    with build_opener(NoRedirect()).open(request, timeout=12) as response:
                        payload = json.loads(response.read(512_000))
                    # Do not retain provider snippets or response diagnostics.
                    hits = [{"title": hit["title"], "url": hit["url"]}
                            for hit in payload["results"][:8] if isinstance(hit.get("title"), str)
                            and isinstance(hit.get("url"), str)]
                    cache[signature] = {"at": time.time(), "hits": hits}
                    self.write(self.cache_path, cache)
                    return hits
                except HTTPError as error:
                    code = error.code
                    if code in {402, 429, 432, 433}:
                        raw = error.headers.get("Retry-After", "")
                        delay = int(raw) if raw.isdecimal() and len(raw) <= 7 else 3600
                        usage["stopped_until"] = time.time() + max(delay, 60)
                        self.write(self.ledger, usage)
                        raise SearchStopped(f"Tavily quota or rate limit HTTP {code}") from None
                    if code < 500:
                        raise SearchStopped(f"Tavily rejected request HTTP {code}") from None
                except (URLError, TimeoutError, OSError, ValueError, KeyError, TypeError):
                    pass
                if not attempt:
                    time.sleep(2)
            raise SearchUnavailable("Tavily network or response failure after bounded retry")
