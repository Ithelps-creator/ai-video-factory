"""Bounded anonymous web discovery and public HTML extraction."""
from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
import ipaddress
import json
import re
import socket
import time
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

AGENT = "LocalVideoFactory"
SEARCH = "https://api.mwmbl.org/api/v2/search/"


class Article(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocked = False
        self.hidden = []
        self.paragraph = None
        self.paragraphs = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "nav", "aside", "footer", "header", "noscript"}:
            self.hidden.append(tag)
        fields = dict(attrs)
        self.blocked |= "data-nosnippet" in fields
        if tag == "meta":
            if (fields.get("name") or "").casefold() in {"robots", AGENT.casefold()}:
                self.blocked |= restricted(fields.get("content") or "")
        if tag == "p" and not self.hidden:
            self.paragraph = []

    def handle_data(self, data):
        if self.paragraph is not None and not self.hidden:
            self.paragraph.append(data)

    def handle_endtag(self, tag):
        if self.hidden and tag == self.hidden[-1]:
            self.hidden.pop()
        if tag == "p" and self.paragraph is not None and not self.hidden:
            passage = " ".join("".join(self.paragraph).split())
            if len(passage) >= 85:
                self.paragraphs.append(passage)
            self.paragraph = None



class References(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.link = None

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "a" and "data-nosnippet" not in fields and "external" in (fields.get("class") or "").split():
            self.link = (fields.get("href") or "", [])

    def handle_data(self, data):
        if self.link is not None:
            self.link[1].append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.link is not None:
            url, words = self.link
            self.links.append({"url": url, "title": " ".join("".join(words).split())})
            self.link = None


def restricted(directives):
    return bool(re.search(r"\b(?:noindex|nosnippet|noarchive|none|max-snippet\s*:\s*\d+)\b",
                          directives, re.I))


def public_page(url):
    parts = urlsplit(url)
    if (len(url) > 2048 or parts.scheme != "https" or not parts.hostname or parts.username or parts.password
            or parts.port not in (None, 443)):
        raise ValueError("expected a public HTTPS URL")
    addresses = {record[4][0] for record in socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)}
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("non-public network destination")
    return parts, sorted(addresses, key=lambda addr: (":" in addr, addr))[0]


def permits(robots, url):
    if not robots.can_fetch(AGENT, url):
        return False
    parts = urlsplit(unquote(url))
    target = urlunsplit(("", "", parts.path or "/", parts.query, ""))
    entries = [entry for entry in [*robots.entries, robots.default_entry]
               if entry is not None and entry.applies_to(AGENT)]
    # Python 3.13's robotparser treats interior wildcards and terminal dollar
    # signs literally. Conservatively honor matching disallows as well.
    for entry in entries:
        for rule in entry.rulelines:
            pattern = unquote(rule.path)
            if rule.allowance or ("*" not in pattern and not pattern.endswith("$")):
                continue
            if pattern.count("*") > 4:
                return False
            literal = pattern.removesuffix("$")
            expression = ".*".join(re.escape(piece) for piece in literal.split("*"))
            if re.match(expression + ("$" if pattern.endswith("$") else ""), target):
                return False
    return True


def fetch_page(url, limit):
    parts, address = public_page(url)
    # Pin the checked public address while preserving the hostname for TLS.
    connection = HTTPSConnection(parts.hostname, timeout=6)
    connection._create_connection = lambda _, *args: socket.create_connection((address, 443), *args)
    try:
        connection.request("GET", urlunsplit(("", "", parts.path or "/", parts.query, "")),
                           headers={"User-Agent": AGENT, "Accept-Encoding": "identity"})
        response = connection.getresponse()
        return response.status, response.headers, response.read(limit + 1)
    finally:
        connection.close()


class WebDiscovery:
    def __init__(self, directory, report, write):
        self.directory = directory
        self.report = report
        self.write = write
        self.cache_file = directory / "web-cache-v3.json"
        try:
            self.cache = json.loads(self.cache_file.read_text())
        except (OSError, ValueError, HTTPException):
            self.cache = {}
        self.robots = {}
        self.last = {}
        self.search_limited = False

    def cached(self, key):
        item = self.cache.get(key)
        if item and time.time() - item["created"] < 86400:
            return item["value"]
        return None

    def save(self, key, value):
        self.cache[key] = {"created": time.time(), "value": value}
        self.write(self.cache_file, self.cache)

    def throttle(self, host, interval=1.1):
        time.sleep(max(0, self.last.get(host, 0) + interval - time.monotonic()))
        self.last[host] = time.monotonic()

    def search(self, query):
        cache_key = "search:" + query
        hits = self.cached(cache_key)
        if hits is not None:
            return hits
        if self.search_limited:
            raise ValueError("anonymous search rate limit reached for this run")
        self.throttle("api.mwmbl.org")
        request = Request(SEARCH + "?" + urlencode({"q": query}), headers={"User-Agent": AGENT})
        try:
            with urlopen(request, timeout=7) as response:
                payload = json.loads(response.read(450_000))
        except HTTPError as error:
            self.search_limited = error.code == 429
            raise
        hits = [{"title": hit["title"], "url": hit["url"]} for hit in payload["results"][:20]
                if isinstance(hit.get("title"), str) and isinstance(hit.get("url"), str)]
        self.save(cache_key, hits)
        return hits

    def redirect(self, url, headers):
        location = headers.get("Location")
        if not location:
            raise ValueError("HTTP redirect missing Location")
        next_url = urljoin(url, location)
        # DNS is checked and pinned again by fetch_page before every actual request.
        if urlsplit(next_url).scheme != "https":
            raise ValueError("HTTP redirect must remain on HTTPS")
        return next_url

    def article(self, url):
        return self.extract(url)[1]

    def extract(self, url):
        visited = set()
        for _ in range(4):
            if url in visited:
                raise ValueError("HTTP redirect loop")
            visited.add(url)
            status, headers, body = self.article_request(url)
            if status not in (301, 302, 303, 307, 308):
                break
            next_url = self.redirect(url, headers)
            self.report("article_redirect", url=url, target=next_url)
            url = next_url
        else:
            raise ValueError("HTTP redirect budget exhausted")
        if status != 200 or headers.get_content_type() != "text/html" or len(body) > 1_500_000:
            raise ValueError(f"article HTTP {status}, unsupported media type, or response too large")
        if restricted(" ".join(headers.get_all("X-Robots-Tag", []))):
            raise ValueError("article extraction restrictions")
        parsed = Article()
        parsed.feed(body.decode(headers.get_content_charset() or "utf-8", errors="replace"))
        if parsed.blocked or not parsed.paragraphs:
            raise ValueError("article has extraction restrictions or no usable paragraphs")
        return url, "\n".join(parsed.paragraphs)[:12_000]

    def article_request(self, url):
        parts = urlsplit(url)
        origin = urlunsplit((parts.scheme, parts.netloc, "", "", ""))
        host = parts.hostname
        if origin not in self.robots:
            try:
                robots_url = origin + "/robots.txt"
                for _ in range(4):
                    self.throttle(urlsplit(robots_url).hostname)
                    status, headers, body = fetch_page(robots_url, 250_000)
                    if status not in (301, 302, 303, 307, 308):
                        break
                    robots_url = self.redirect(robots_url, headers)
                else:
                    raise ValueError("robots.txt redirect budget exhausted")
                robots = RobotFileParser()
                if status == 200 and len(body) <= 250_000:
                    robots.parse(body.decode("utf-8", errors="replace").splitlines())
                elif status in (404, 410):
                    robots.allow_all = True
                else:
                    raise ValueError(f"robots.txt HTTP {status} or response too large")
                self.robots[origin] = robots
            except (OSError, ValueError, HTTPException):
                self.robots[origin] = None
                raise
        robots = self.robots[origin]
        if robots is None or not permits(robots, url):
            raise ValueError("robots policy prevents extraction")
        rate = robots.request_rate(AGENT)
        interval = max(1.1, robots.crawl_delay(AGENT) or 0, rate.seconds / rate.requests if rate and rate.requests else 0)
        if interval > 8:
            raise ValueError("site crawl delay exceeds extraction budget")
        self.throttle(host, interval)
        return fetch_page(url, 1_500_000)

    def reference_hits(self, query, eligible):
        origin = "https://en.wikipedia.org"
        key = "reference-links-v1:" + query
        saved = self.cached(key)
        if saved is not None:
            return saved
        url = origin + "/w/rest.php/v1/search/page?" + urlencode({"q": query, "limit": 1})
        status, headers, body = self.article_request(url)
        if status != 200 or len(body) > 1_500_000:
            raise HTTPError(url, status, "Wikipedia discovery unavailable", headers, None)
        pages = json.loads(body)["pages"]
        hits = []
        if pages:
            url = origin + "/w/rest.php/v1/page/" + quote(pages[0]["key"], safe="") + "/html"
            status, headers, body = self.article_request(url)
            if status != 200 or len(body) > 1_500_000:
                raise HTTPError(url, status, "Wikipedia references unavailable", headers, None)
            if restricted(" ".join(headers.get_all("X-Robots-Tag", []))):
                raise ValueError("Wikipedia reference page restricts extraction")
            parser = References()
            parser.feed(body.decode("utf-8", errors="replace"))
            terms = set(re.findall(r"\w{4,}", query.casefold()))
            hits = [hit for hit in parser.links if hit["url"].startswith("https://")
                    and hit["title"] and eligible(hit)]
            hits = sorted(hits, key=lambda h: len(terms & set(re.findall(r"\w{4,}", h["title"].casefold()))),
                          reverse=True)[:4]
        self.save(key, hits)
        return hits

    def sources(self, query, *, hits=None, maximum=4, eligible=None):
        hits = self.search(query) if hits is None else hits
        if eligible is not None:
            hits = [hit for hit in hits if eligible(hit)]
        # Prefer institutional and educational pages while retaining general results.
        hits = sorted(hits, key=lambda h: not bool(re.search(
            r"\.(?:edu|gov)(?:\.[a-z]{2})?$", urlsplit(h["url"]).hostname or "", re.I)))
        sources = []
        for hit in hits[:8]:
            url = hit["url"]
            key = "article-v4:" + url
            try:
                source = self.cached(key)
                if source is None:
                    final_url, body = self.extract(url)
                    source = {"url": final_url, "discovery_url": url, "text": body}
                    self.save(key, source)
            except (OSError, ValueError, LookupError, HTTPException) as error:
                self.report("article_skipped", url=url, reason=str(error))
                continue
            sources.append({**hit, **source})
            if len(sources) >= maximum:
                break
        return sources
