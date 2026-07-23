from __future__ import annotations

import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import urlopen

from config import DATA_DIR
from storage import normalize_domain

USOM_ADDRESS_API = "https://siberguvenlik.gov.tr/api/address/index"
USOM_CACHE_PATH = DATA_DIR / "usom_domains.json"
USOM_CATEGORY_BY_DESCRIPTION = {
    "PH": "phishing",
    "BP": "phishing",
    "MD": "malware",
    "MU": "malware",
    "MC": "malware",
}
_cached_mtime_ns = -1
_cached_categories: dict[str, frozenset[str]] = {"phishing": frozenset(), "malware": frozenset()}
_last_cache_check = 0.0


def _hostname_from_address(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    parsed = urlparse(value if "://" in value else "//" + value)
    return normalize_domain(parsed.hostname or "")


def _load_cache() -> dict[str, object]:
    if not USOM_CACHE_PATH.exists():
        return {"categories": {"phishing": [], "malware": []}}
    try:
        return json.loads(USOM_CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"categories": {"phishing": [], "malware": []}}


def usom_feed_is_stale(max_age_hours: int = 6) -> bool:
    """Return true if no usable cache exists or it is older than the refresh window."""
    updated_at = _load_cache().get("updated_at")
    if not isinstance(updated_at, str):
        return True
    try:
        timestamp = datetime.fromisoformat(updated_at)
        if timestamp.tzinfo is None:
            return True
        return datetime.now(UTC) - timestamp > timedelta(hours=max_age_hours)
    except ValueError:
        return True


def usom_domains_for_category(category: str) -> frozenset[str]:
    """Read a changed local cache at most once per minute per process."""
    global _cached_mtime_ns, _cached_categories, _last_cache_check
    now = time.monotonic()
    if now - _last_cache_check >= 60:
        _last_cache_check = now
        try:
            mtime_ns = USOM_CACHE_PATH.stat().st_mtime_ns
        except OSError:
            mtime_ns = -1
        if mtime_ns != _cached_mtime_ns:
            categories = _load_cache().get("categories", {})
            _cached_categories = {
                name: frozenset(values if isinstance(values, list) else [])
                for name, values in (categories.items() if isinstance(categories, dict) else [])
            }
            _cached_mtime_ns = mtime_ns
    return _cached_categories.get(category, frozenset())


def matches_domain(domain: str, domains: frozenset[str]) -> bool:
    """Return true for an exact domain or any parent-domain match."""
    labels = normalize_domain(domain).split(".")
    return any(".".join(labels[index:]) in domains for index in range(len(labels)))


def matches_usom_feed(domain: str, category: str) -> bool:
    return matches_domain(domain, usom_domains_for_category(category))


def refresh_usom_feed(max_criticality: int = 4, timeout: int = 30) -> dict[str, object]:
    """Download the public official feed and atomically replace the local cache.

    The official API rates criticality from 1 (highest) to 10 (lowest). DNS can
    act on domains only, so URL entries are reduced to their host name.
    """
    if not 1 <= max_criticality <= 10:
        raise ValueError("max_criticality must be between 1 and 10")

    previous = _load_cache()
    previous_categories = previous.get("categories", {})
    categories: dict[str, set[str]] = {
        category: set(previous_categories.get(category, [])) if isinstance(previous_categories, dict) else set()
        for category in ("phishing", "malware")
    }
    # A full historical API export is very large and adds little protection over
    # recent intelligence. Bootstrap with 30 days, then overlap by two days on
    # subsequent runs so delayed records are not missed.
    days_back = 2 if previous.get("updated_at") else 30
    query_start = (datetime.now(UTC) - timedelta(days=days_back)).date().isoformat()
    scanned = 0
    for address_type in ("domain", "url"):
        page = 1
        while True:
            query = urlencode(
                {"type": address_type, "per-page": 9999, "page": page, "date_gte": query_start}
            )
            with urlopen(f"{USOM_ADDRESS_API}?{query}", timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            models = payload.get("models", [])
            if not isinstance(models, list):
                raise ValueError("USOM API response does not contain a model list")
            scanned += len(models)
            for item in models:
                if not isinstance(item, dict):
                    continue
                category = USOM_CATEGORY_BY_DESCRIPTION.get(str(item.get("desc", "")))
                criticality = item.get("criticality_level")
                if category is None or not isinstance(criticality, int) or criticality > max_criticality:
                    continue
                domain = _hostname_from_address(str(item.get("url", "")))
                if domain and "." in domain:
                    categories[category].add(domain)
            page_count = int(payload.get("pageCount", 0) or 0)
            if page >= page_count:
                break
            page += 1

    result = {
        "source": "T.C. Siber Guvenlik Baskanligi public API",
        "endpoint": USOM_ADDRESS_API,
        "updated_at": datetime.now(UTC).isoformat(),
        "query_start": query_start,
        "max_criticality": max_criticality,
        "scanned_records": scanned,
        "categories": {category: sorted(domains) for category, domains in categories.items()},
    }
    DATA_DIR.mkdir(exist_ok=True)
    temporary = USOM_CACHE_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporary.replace(USOM_CACHE_PATH)
    global _cached_mtime_ns, _last_cache_check
    _cached_mtime_ns = -1
    _last_cache_check = 0.0
    return result
