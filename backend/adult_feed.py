from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from config import DATA_DIR
from storage import normalize_domain
from threat_feed import matches_domain

ADULT_FEED_URL = "https://raw.githubusercontent.com/blocklistproject/Lists/master/porn.txt"
ADULT_DOMAINS_PATH = DATA_DIR / "adult_domains.txt"
ADULT_METADATA_PATH = DATA_DIR / "adult_feed_metadata.json"
MINIMUM_ACCEPTED_DOMAINS = 1_000
MAXIMUM_ACCEPTED_DOMAINS = 2_000_000
DOMAIN_PATTERN = re.compile(r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z")

_cached_mtime_ns = -1
_cached_domains = frozenset()
_last_cache_check = 0.0


def _load_metadata() -> dict[str, object]:
    try:
        payload = json.loads(ADULT_METADATA_PATH.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def adult_feed_is_stale(max_age_hours: int = 24) -> bool:
    updated_at = _load_metadata().get("updated_at")
    if not isinstance(updated_at, str) or not ADULT_DOMAINS_PATH.exists():
        return True
    try:
        timestamp = datetime.fromisoformat(updated_at)
        return timestamp.tzinfo is None or datetime.now(UTC) - timestamp > timedelta(hours=max_age_hours)
    except ValueError:
        return True


def _extract_domain(line: str) -> str:
    value = line.split("#", 1)[0].strip()
    if not value:
        return ""
    fields = value.split()
    if fields[0] in {"0.0.0.0", "127.0.0.1", "::", "::1"}:
        if len(fields) < 2:
            return ""
        value = fields[1]
    else:
        value = fields[0]
    domain = normalize_domain(value)
    if not DOMAIN_PATTERN.fullmatch(domain):
        return ""
    return domain


def adult_domains() -> frozenset[str]:
    """Load a changed adult feed at most once per minute per process."""
    global _cached_mtime_ns, _cached_domains, _last_cache_check
    now = time.monotonic()
    if now - _last_cache_check >= 60:
        _last_cache_check = now
        try:
            mtime_ns = ADULT_DOMAINS_PATH.stat().st_mtime_ns
        except OSError:
            mtime_ns = -1
        if mtime_ns != _cached_mtime_ns:
            try:
                _cached_domains = frozenset(
                    line.strip() for line in ADULT_DOMAINS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()
                )
            except OSError:
                _cached_domains = frozenset()
            _cached_mtime_ns = mtime_ns
    return _cached_domains


def matches_adult_feed(domain: str) -> bool:
    return matches_domain(domain, adult_domains())


def refresh_adult_feed(timeout: int = 45) -> dict[str, object]:
    """Atomically refresh the curated adult-domain feed with HTTP validators."""
    metadata = _load_metadata()
    headers = {"User-Agent": "FamSecur/0.1 (+local-family-dns-filter)"}
    if isinstance(metadata.get("etag"), str):
        headers["If-None-Match"] = metadata["etag"]
    if isinstance(metadata.get("last_modified"), str):
        headers["If-Modified-Since"] = metadata["last_modified"]

    DATA_DIR.mkdir(exist_ok=True)
    temporary = ADULT_DOMAINS_PATH.with_suffix(".tmp")
    try:
        request = Request(ADULT_FEED_URL, headers=headers)
        with urlopen(request, timeout=timeout) as response, temporary.open("w", encoding="utf-8", newline="\n") as output:
            count = 0
            digest = hashlib.sha256()
            for raw_line in response:
                domain = _extract_domain(raw_line.decode("utf-8", errors="replace"))
                if not domain:
                    continue
                encoded = (domain + "\n").encode("utf-8")
                output.write(encoded.decode("utf-8"))
                digest.update(encoded)
                count += 1
                if count > MAXIMUM_ACCEPTED_DOMAINS:
                    raise ValueError("Adult feed exceeded the configured domain limit")
    except HTTPError as error:
        if error.code == 304 and ADULT_DOMAINS_PATH.exists():
            metadata["checked_at"] = datetime.now(UTC).isoformat()
            ADULT_METADATA_PATH.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            return {"status": "not_modified", "domains": int(metadata.get("domains", 0) or 0)}
        raise
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    if count < MINIMUM_ACCEPTED_DOMAINS:
        temporary.unlink(missing_ok=True)
        raise ValueError("Adult feed was unexpectedly small; keeping the previous verified list")

    temporary.replace(ADULT_DOMAINS_PATH)
    result = {
        "source": "The Block List Project Porn Block List",
        "source_url": ADULT_FEED_URL,
        "updated_at": datetime.now(UTC).isoformat(),
        "checked_at": datetime.now(UTC).isoformat(),
        "etag": response.headers.get("ETag"),
        "last_modified": response.headers.get("Last-Modified"),
        "domains": count,
        "sha256": digest.hexdigest(),
    }
    ADULT_METADATA_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    global _cached_mtime_ns, _last_cache_check
    _cached_mtime_ns = -1
    _last_cache_check = 0.0
    return {"status": "updated", "domains": count, "sha256": result["sha256"]}
