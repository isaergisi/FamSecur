from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import secrets
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CONFIG_PATH = DATA_DIR / "config.json"
INITIAL_TOKEN_PATH = DATA_DIR / "initial-admin-token.txt"

DEFAULT_POLICY = {
    "enabled_categories": ["gambling", "adult", "drugs", "phishing", "malware"],
    "enforcement_mode": "silent",
    "risk_threshold": 70,
    "upstream_dns": "1.1.1.1",
    "portal_ip": "0.0.0.0",
}


def _token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def load_config() -> dict[str, Any]:
    DATA_DIR.mkdir(exist_ok=True)
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    token = os.environ.get("FAMSECUR_ADMIN_TOKEN") or secrets.token_urlsafe(24)
    config = {"admin_token_hash": _token_hash(token), "policy": DEFAULT_POLICY}
    save_config(config)
    if "FAMSECUR_ADMIN_TOKEN" not in os.environ:
        INITIAL_TOKEN_PATH.write_text(
            "FamSecur ilk yönetici erişim anahtarı:\n" + token + "\n"
            "Bu dosyayı girişten sonra güvenli bir yere taşıyın veya silin.\n",
            encoding="utf-8",
        )
    return config


def save_config(config: dict[str, Any]) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    temp_path = CONFIG_PATH.with_suffix(".tmp")
    temp_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_path.replace(CONFIG_PATH)


def get_policy() -> dict[str, Any]:
    return load_config()["policy"]


def update_policy(payload: dict[str, Any]) -> dict[str, Any]:
    config = load_config()
    policy = config["policy"]
    allowed_categories = {"gambling", "adult", "drugs", "phishing", "malware"}
    if "enabled_categories" in payload:
        values = payload["enabled_categories"]
        if not isinstance(values, list) or not set(values).issubset(allowed_categories):
            raise ValueError("Geçersiz kategori listesi")
        policy["enabled_categories"] = values
    if "enforcement_mode" in payload:
        if payload["enforcement_mode"] not in {"silent", "notice"}:
            raise ValueError("Geçersiz engelleme modu")
        policy["enforcement_mode"] = payload["enforcement_mode"]
    if "risk_threshold" in payload:
        threshold = int(payload["risk_threshold"])
        if not 1 <= threshold <= 100:
            raise ValueError("Eşik 1 ile 100 arasında olmalıdır")
        policy["risk_threshold"] = threshold
    if "upstream_dns" in payload:
        try:
            parsed_upstream = ipaddress.ip_address(str(payload["upstream_dns"]))
        except ValueError as error:
            raise ValueError("Upstream DNS geçerli bir IPv4 adresi olmalıdır") from error
        if parsed_upstream.version != 4:
            raise ValueError("MVP upstream DNS için IPv4 adresi bekler")
        policy["upstream_dns"] = str(parsed_upstream)
    if "portal_ip" in payload:
        try:
            parsed_ip = ipaddress.ip_address(str(payload["portal_ip"]))
        except ValueError as error:
            raise ValueError("Uyarı sayfası için geçerli bir IP adresi girin") from error
        if parsed_ip.version != 4:
            raise ValueError("MVP uyarı sayfası için IPv4 adresi bekler")
        policy["portal_ip"] = str(parsed_ip)
    save_config(config)
    return policy


def verify_token(token: str) -> bool:
    return secrets.compare_digest(load_config()["admin_token_hash"], _token_hash(token))
