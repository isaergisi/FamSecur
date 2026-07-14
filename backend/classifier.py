from __future__ import annotations

from dataclasses import asdict, dataclass
from urllib.parse import urlparse

from storage import is_whitelisted, normalize_domain

CATEGORY_LABELS = {
    "gambling": "Kumar / bahis",
    "adult": "Yetişkin içerik",
    "drugs": "Uyuşturucu",
    "phishing": "Dolandırıcılık / phishing",
    "malware": "Kötü amaçlı yazılım",
}

# Açıklanabilir ilk katman: yanlış pozitif riskini denetlemek kolaydır.
SIGNALS: dict[str, tuple[str, ...]] = {
    "gambling": ("bahis", "casino", "bet", "betting", "poker", "slot", "jackpot", "kumar"),
    "adult": ("porn", "porno", "xxx", "adult", "sexcam", "escort"),
    "drugs": ("cocaine", "cannabis-shop", "weed-shop", "buy-mdma", "buy-lsd"),
    "phishing": ("verify-wallet", "wallet-verify", "account-verify", "login-secure", "gift-card"),
    "malware": ("crack-download", "keygen", "free-ransomware", "malware-download"),
}
RISKY_TLDS = {"zip", "mov", "top", "xyz", "click", "gq", "work"}


@dataclass(frozen=True)
class Decision:
    domain: str
    action: str
    category: str | None
    category_label: str | None
    score: int
    reasons: list[str]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _domain_from_input(value: str) -> str:
    value = value.strip().lower()
    if "://" in value:
        value = urlparse(value).hostname or ""
    return normalize_domain(value)


def analyze_domain(value: str, enabled_categories: list[str], threshold: int) -> Decision:
    domain = _domain_from_input(value)
    if not domain:
        return Decision("", "allow", None, None, 0, ["Alan adı çözümlenemedi"])
    if is_whitelisted(domain):
        return Decision(domain, "allow", None, None, 0, ["Beyaz listede izinli"])

    labels = domain.replace("-", ".").replace("_", ".").split(".")
    scores: dict[str, int] = {category: 0 for category in SIGNALS}
    matches: dict[str, list[str]] = {category: [] for category in SIGNALS}
    for category, words in SIGNALS.items():
        for word in words:
            if word in domain:
                # Tam alan adı bileşeni güçlü bir sinyaldir; rastlantısal alt
                # dizeler (ör. "better" içindeki "bet") tek başına eşiği aşmaz.
                scores[category] += 75 if word in labels else 35
                matches[category].append(word)
    tld = domain.rsplit(".", 1)[-1] if "." in domain else ""
    if tld in RISKY_TLDS:
        for category in scores:
            if scores[category]:
                scores[category] += 12
                matches[category].append(f".{tld} yüksek riskli TLD")
    if len(domain) > 55 or domain.count("-") >= 4:
        for category in scores:
            if scores[category]:
                scores[category] += 8
                matches[category].append("olağandışı alan adı biçimi")

    category = max(scores, key=scores.get)
    score = min(scores[category], 100)
    reasons = matches[category] or ["Zararlı sinyal bulunamadı"]
    is_enabled = category in enabled_categories
    action = "block" if score >= threshold and is_enabled else "allow"
    return Decision(domain, action, category if score else None, CATEGORY_LABELS.get(category) if score else None, score, reasons)
