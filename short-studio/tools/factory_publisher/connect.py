"""Interactive host-only account setup. Credentials never reach the dashboard."""
import argparse
import base64
import getpass
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import hmac
import json
from pathlib import Path
import secrets
import sys
import time
from urllib.parse import parse_qs, urlsplit
import webbrowser

from . import keychain
from .platforms import Instagram, TOKEN, YouTube, query, require_id, transport
from .store import Store

ROOT = Path(__file__).resolve().parents[2]
SCOPES = ("youtube.upload", "youtube.readonly", "yt-analytics.readonly")


def google_consent(client):
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(32)
    reply = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            parsed = urlsplit(self.path)
            params = parse_qs(parsed.query)
            if (self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}" or parsed.path != "/callback"
                    or not hmac.compare_digest(params.get("state", [""])[0], state)):
                self.send_error(400)
                return
            for field in ("code", "error"):
                if field in params:
                    reply[field] = params[field][0]
            content = b"You may close this tab and return to the local Publisher terminal."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    with HTTPServer(("127.0.0.1", 0), Callback) as listener:
        redirect = f"http://127.0.0.1:{listener.server_port}/callback"
        url = query("https://accounts.google.com/o/oauth2/v2/auth", client_id=client["client_id"],
                    redirect_uri=redirect, response_type="code", state=state, code_challenge=challenge,
                    code_challenge_method="S256", access_type="offline", prompt="consent select_account",
                    scope=" ".join(f"https://www.googleapis.com/auth/{scope}" for scope in SCOPES))
        listener.timeout = 1
        if not webbrowser.open(url):
            raise ValueError("Could not open the OAuth browser")
        print("Choose the intended YouTube channel in the browser and grant consent.", flush=True)
        deadline = time.monotonic()+180
        while not reply and time.monotonic()<deadline:
            listener.handle_request()
    if not reply.get("code"):
        raise ValueError("YouTube consent was cancelled or timed out")
    result = transport("POST", TOKEN, fields={"client_id": client["client_id"],
        "client_secret": client.get("client_secret", ""), "code": reply["code"],
        "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier})[0]
    if not result.get("refresh_token"):
        raise ValueError("Google did not return offline authorization. Revoke this app and reconnect.")
    return {"client_id": client["client_id"], "client_secret": client.get("client_secret", ""),
            "refresh_token": result["refresh_token"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="platform", required=True)
    yt = sub.add_parser("youtube")
    yt.add_argument("--client-file", required=True, type=Path)
    yt.add_argument("--expect-channel", required=True, help="Exact channel ID beginning with UC")
    ig = sub.add_parser("instagram")
    ig.add_argument("--page-id", required=True)
    ig.add_argument("--expect", required=True, help="Expected exact @username or Instagram ID")
    ig.add_argument("--api-version", default="v27.0")
    ig.add_argument("--token-health", action="store_true", help="Store a same-app debugger token in Keychain")
    args = parser.parse_args()
    if args.platform == "youtube":
        expected = require_id(args.expect_channel)
        if not expected.startswith("UC"):
            raise ValueError("Supply the intended YouTube channel ID beginning with UC")
        try:
            client = json.loads(args.client_file.read_text())["installed"]
            credentials = google_consent(client)
        except (OSError, KeyError, json.JSONDecodeError):
            raise ValueError("Provide a Google Desktop app OAuth credentials JSON file") from None
        platform = YouTube(credentials=credentials)
    else:
        page = require_id(args.page_id)
        expected = args.expect.removeprefix("@").casefold()
        credentials = {"page": page, "version": args.api_version,
                       "token": getpass.getpass("Paste Page access token (input hidden): ").strip(),
                       "user_token": getpass.getpass("Optional Facebook User token for Insights (input hidden): ").strip()}
        if not credentials["token"]:
            raise ValueError("A Page access token is required")
        if args.token_health:
            credentials["debug_token"] = getpass.getpass("Same-app debugger access token (input hidden): ").strip()
            health = Instagram(credentials=credentials).credential_health()
            if not health["valid"] or health.get("expires_at", 0) and health["expires_at"] <= time.time():
                raise ValueError("Meta reports the Page token is invalid or expired.")
        platform = Instagram(credentials=credentials)
    identity, label = platform.account()
    if args.platform == "youtube":
        matches = expected == identity
    else:
        matches = expected in {identity.casefold(), label.removeprefix("@").casefold()}
    if not matches:
        raise ValueError(f"Account mismatch. OAuth returned {label} ({identity}). No credential stored.")
    if input(f"Type CONNECT to save {label} ({identity}) to this Publisher: ") != "CONNECT":
        raise ValueError("Cancelled. No credential stored.")
    keychain.put(args.platform, credentials)
    Store(ROOT).record_account(args.platform, identity, label)
    print(f"Connected {label} ({identity}). No media uploaded.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyboardInterrupt) as error:
        print(f"Connection stopped: {error}" if isinstance(error, ValueError) else "Connection stopped.", file=sys.stderr)
        sys.exit(1)
