from __future__ import annotations

import hashlib
import hmac
import json
import mimetypes
import os
import secrets
import time
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, unquote, urlparse

from classifier import CATEGORY_LABELS, analyze_domain
from adult_feed import adult_feed_is_stale, refresh_adult_feed
from config import load_config, update_policy, verify_token
from storage import add_whitelist, event_stats, events, initialize, prune_events, remove_whitelist, whitelist
from threat_feed import refresh_usom_feed, usom_feed_is_stale

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"
SESSION_SECONDS = 8 * 60 * 60
MAX_BODY_BYTES = 16_384


def refresh_usom_in_background() -> None:
    """Keep the local threat cache fresh without delaying the control panel."""
    if not usom_feed_is_stale():
        return
    try:
        result = refresh_usom_feed()
        categories = result["categories"]
        print(
            "USOM threat feed updated "
            f"(phishing: {len(categories['phishing'])}, malware: {len(categories['malware'])})."
        )
    except (OSError, ValueError, TimeoutError):
        print("USOM threat feed could not be refreshed; the last local cache remains active.")


def refresh_adult_feed_in_background() -> None:
    if not adult_feed_is_stale():
        return
    try:
        result = refresh_adult_feed()
        print(f"Adult domain feed {result['status']} ({result['domains']} domains).")
    except (OSError, ValueError, TimeoutError):
        print("Adult domain feed could not be refreshed; the last local cache remains active.")


def session_signature(timestamp: str) -> str:
    secret = load_config()["admin_token_hash"].encode("ascii")
    return hmac.new(secret, timestamp.encode("ascii"), hashlib.sha256).hexdigest()


def make_session() -> str:
    timestamp = str(int(time.time()))
    return timestamp + "." + session_signature(timestamp)


def has_valid_session(headers) -> bool:
    try:
        cookies = SimpleCookie(headers.get("Cookie"))
        value = cookies.get("famsecur_session")
        if not value:
            return False
        timestamp, signature = value.value.split(".", 1)
        return (
            int(timestamp) + SESSION_SECONDS >= time.time()
            and hmac.compare_digest(signature, session_signature(timestamp))
        )
    except (ValueError, AttributeError):
        return False


class FamSecurHandler(BaseHTTPRequestHandler):
    server_version = "FamSecur/0.1"

    def log_message(self, fmt: str, *args) -> None:
        # Alan adı veya istemci etkinliğini uygulama günlüğüne yazmamak için susturulur.
        return

    def send_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'")
        self.send_header("Cache-Control", "no-store")

    def send_json(self, payload: object, status: HTTPStatus = HTTPStatus.OK, extra_headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_security_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict[str, object]:
        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length <= 0 or content_length > MAX_BODY_BYTES:
            raise ValueError("Geçersiz istek gövdesi")
        data = json.loads(self.rfile.read(content_length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON nesnesi bekleniyor")
        return data

    def require_auth(self) -> bool:
        if has_valid_session(self.headers):
            return True
        self.send_json({"error": "Oturum gerekli"}, HTTPStatus.UNAUTHORIZED)
        return False

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self.send_json({"status": "ok", "service": "famsecur-dashboard"})
            return
        if parsed.path.startswith("/api/"):
            if not self.require_auth():
                return
            query = parse_qs(parsed.query)
            if parsed.path == "/api/policy":
                self.send_json({"policy": load_config()["policy"], "categories": CATEGORY_LABELS})
                return
            if parsed.path == "/api/whitelist":
                self.send_json({"items": whitelist()})
                return
            if parsed.path == "/api/events":
                self.send_json({"items": events(query.get("limit", ["100"])[0]), "stats": event_stats()})
                return
            self.send_json({"error": "Bulunamadı"}, HTTPStatus.NOT_FOUND)
            return
        self.serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            payload = self.read_json()
            if parsed.path == "/api/auth":
                token = str(payload.get("token", ""))
                if not verify_token(token):
                    self.send_json({"error": "Erişim anahtarı geçersiz"}, HTTPStatus.UNAUTHORIZED)
                    return
                self.send_json(
                    {"ok": True},
                    extra_headers={"Set-Cookie": f"famsecur_session={make_session()}; HttpOnly; SameSite=Strict; Path=/"},
                )
                return
            if not self.require_auth():
                return
            if parsed.path == "/api/policy":
                self.send_json({"policy": update_policy(payload)})
                return
            if parsed.path == "/api/whitelist":
                self.send_json({"item": add_whitelist(str(payload.get("domain", "")), str(payload.get("note", "")))}, HTTPStatus.CREATED)
                return
            if parsed.path == "/api/analyze":
                policy = load_config()["policy"]
                decision = analyze_domain(
                    str(payload.get("domain", "")), policy["enabled_categories"], int(policy["risk_threshold"])
                )
                self.send_json({"decision": decision.to_dict()})
                return
            self.send_json({"error": "Bulunamadı"}, HTTPStatus.NOT_FOUND)
        except (TypeError, ValueError, json.JSONDecodeError) as error:
            self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        if not self.require_auth():
            return
        if parsed.path.startswith("/api/whitelist/"):
            remove_whitelist(unquote(parsed.path.rsplit("/", 1)[-1]))
            self.send_json({"ok": True})
            return
        self.send_json({"error": "Bulunamadı"}, HTTPStatus.NOT_FOUND)

    def serve_static(self, requested_path: str) -> None:
        relative = "index.html" if requested_path in {"", "/"} else requested_path.lstrip("/")
        path = (FRONTEND_DIR / relative).resolve()
        if FRONTEND_DIR.resolve() not in path.parents and path != FRONTEND_DIR.resolve():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if not path.is_file():
            path = FRONTEND_DIR / "index.html"
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_security_headers()
        self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class BlockedPageHandler(BaseHTTPRequestHandler):
    """Görünür engelleme tercihinde kullanılabilecek içeriksiz HTTP sayfası."""

    server_version = "FamSecur-BlockPage/0.1"

    def log_message(self, fmt: str, *args) -> None:
        return

    def send_page(self, include_body: bool) -> None:
        page = (FRONTEND_DIR / "blocked.html").read_bytes()
        self.send_response(HTTPStatus.FORBIDDEN)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self'")
        self.end_headers()
        if include_body:
            self.wfile.write(page)

    def do_GET(self) -> None:
        self.send_page(True)

    def do_HEAD(self) -> None:
        self.send_page(False)


def main() -> None:
    initialize()
    prune_events()
    load_config()
    Thread(target=refresh_usom_in_background, daemon=True).start()
    Thread(target=refresh_adult_feed_in_background, daemon=True).start()
    host = os.environ.get("FAMSECUR_HOST", "127.0.0.1")
    port = int(os.environ.get("FAMSECUR_PORT", "8080"))
    block_host = os.environ.get("FAMSECUR_BLOCK_HOST", "0.0.0.0")
    block_port = int(os.environ.get("FAMSECUR_BLOCK_PORT", "8081"))
    print(f"FamSecur paneli http://{host}:{port} üzerinde çalışıyor")
    if os.environ.get("FAMSECUR_ADMIN_TOKEN") is None:
        print("İlk erişim anahtarı data/initial-admin-token.txt dosyasındadır.")
    print("Gizlilik ilkesi: DNS olayları yalnızca engellenen alan adlarında kaydedilir.")
    block_server = ThreadingHTTPServer((block_host, block_port), BlockedPageHandler)
    Thread(target=block_server.serve_forever, daemon=True).start()
    print(f"HTTP engel sayfası http://{block_host}:{block_port} üzerinde çalışıyor.")
    with ThreadingHTTPServer((host, port), FamSecurHandler) as server:
        try:
            server.serve_forever()
        finally:
            block_server.shutdown()


if __name__ == "__main__":
    main()
