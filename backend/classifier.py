from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from storage import is_whitelisted, normalize_domain
from adult_feed import matches_adult_feed
from threat_feed import matches_usom_feed

CATEGORY_LABELS = {
    "gambling": "Kumar / bahis",
    "adult": "Yetişkin içerik",
    "drugs": "Uyuşturucu",
    "phishing": "Dolandırıcılık / phishing",
    "malware": "Kötü amaçlı yazılım",
}

# Kumar kategorisi, ebeveynin talebiyle yüksek yakalama modunda çalışır. Bu
# havuz genel terimleri, oyun türlerini, bahis terimlerini ve kamuya açık
# listelerde gözlenen yaygın marka parçalarını içerir.
GAMBLING_SIGNALS = (
    # Türkçe bahis ve şans oyunu terimleri
    "bahis", "bahse", "bahsin", "bahisci", "iddaa", "iddaa", "kupon", "oran",
    "canlibahis", "canlioran", "tahmin", "tuttur", "toto", "piyango", "tombala",
    "kazikazan", "sans", "talih", "rulet", "kumar", "kasino",
    # İngilizce genel bahis terimleri
    "bet", "betting", "bettor", "bookmaker", "bookie", "sportsbook", "sportbook",
    "wager", "wagering", "odds", "parlay", "propbet", "tipster", "gamble",
    "gambling", "igaming", "casino", "casin", "livecasino",
    # Casino oyunları ve sağlayıcı terimleri
    "slot", "slots", "freespin", "spin", "megaways", "poker", "holdem",
    "blackjack", "baccarat", "roulette", "craps", "bingo", "keno", "lottery",
    "jackpot", "sweepstake", "raffle", "pragmatic", "evolution", "netent",
    "microgaming", "playtech", "betsoft", "pushgaming", "nolimit",
    # Yüksek yakalama için istenen kazanım / promosyon kelimeleri
    "win", "winner", "winning", "lucky", "fortune", "prize", "bonus", "cash",
    # Kamuya açık listelerde görülen yaygın bahis marka/ad parçaları
    "matbet", "rexbet", "mobilbahis", "ngsbahis", "oddsring", "hiperbet",
    "casinodunya", "betsat", "betebet", "betboo", "betbaba", "baymavi",
    "bahsegel", "bahisnow", "artemisbet", "melbet", "wsbetting", "vogbet",
    "bahigo", "betpas", "bahsine", "bahsegir", "betist", "bahisarena",
    "vikabet", "wonnodds", "wettenbet", "truvabet", "tipbet", "tempobet",
    "sekabet", "adiosbet", "xbet", "vdcasino", "parasino", "bet365",
    "betano", "betfair", "betway", "betwinner",
)

# Tek başına güçlü yetişkin içerik göstergesi olan terimler ve özellikle talep
# edilen yaygın Türkçe alan adı/marka parçaları doğrudan eşik üstüne çıkar.
ADULT_HIGH_CONFIDENCE_SIGNALS = (
    "porn", "porno", "xxx", "adult", "sexcam", "erotic", "erotik", "nude",
    "naked", "hentai", "camgirl", "fetish", "bdsm", "nsfw", "gangbang",
    "masturb", "orgasm", "hardcore", "striptease", "blowjob", "sakso",
    "seks", "bosal", "azgin", "azmak", "milf", "sikis", "sikmek",
    "7dk", "doeda", "badtv", "yetiskin", "cinsel",
)

# Bu parçalar masum adlarda da görülebilir. Tek başına 35 puan üretir; ikinci
# bir yetişkin sinyaliyle birlikte engel eşiğine ulaşır veya doğrulanmış domain
# beslemesindeki kayıt üzerinden 100 puan alır.
ADULT_AMBIGUOUS_SIGNALS = (
    "sex", "teen", "31", "arzu", "webcam", "escort", "mature", "swinger",
)
ADULT_SIGNALS = ADULT_HIGH_CONFIDENCE_SIGNALS + ADULT_AMBIGUOUS_SIGNALS

# Açıklanabilir ilk katman: diğer kategorilerde yanlış pozitif riski daha
# düşük puanlamayla denetlenir.
SIGNALS: dict[str, tuple[str, ...]] = {
    "gambling": GAMBLING_SIGNALS,
    "adult": ADULT_SIGNALS,
    "drugs": ("cocaine", "cannabis-shop", "weed-shop", "buy-mdma", "buy-lsd"),
    "phishing": ("verify-wallet", "wallet-verify", "account-verify", "login-secure", "gift-card"),
    "malware": ("crack-download", "keygen", "free-ransomware", "malware-download"),
}
RISKY_TLDS = {"zip", "mov", "top", "xyz", "click", "gq", "work"}
OFFICIAL_GAMBLING_FEED = Path(__file__).with_name("feeds") / "poland_official_gambling_domains_20260723.txt"


@lru_cache(maxsize=1)
def _official_gambling_domains() -> frozenset[str]:
    """Load the versioned official gambling feed once per DNS process."""
    try:
        return frozenset(
            line.strip().lower()
            for line in OFFICIAL_GAMBLING_FEED.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        )
    except OSError:
        # The heuristic layer remains available if a deployment omits the feed.
        return frozenset()


def _matches_official_gambling_feed(domain: str) -> bool:
    """Match an exact domain or a subdomain without overmatching lookalikes."""
    return any(domain == entry or domain.endswith("." + entry) for entry in _official_gambling_domains())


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


def _signal_score(label: str, word: str) -> tuple[int, str]:
    """Return a score and explanation for one label/signal match.

    A plain substring may be incidental (for example ``bet`` in ``better``).
    A keyword combined with a number is a stronger, commonly used domain-name
    variant (for example ``bet2x`` or ``casino777``) and should be treated like
    an exact keyword.
    """
    if label.count(word) >= 2:
        return 80, f"tekrarlanan risk sinyali ({word} × {label.count(word)})"

    if label == word:
        return 75, word

    if label.startswith(word):
        suffix = label[len(word) :]
        if suffix.isalnum() and any(char.isdigit() for char in suffix):
            return 75, f"{word} + sayısal varyasyon ({label})"

    if label.endswith(word):
        prefix = label[: -len(word)]
        if prefix.isalnum() and any(char.isdigit() for char in prefix):
            return 75, f"{word} + sayısal varyasyon ({label})"

    return 35, word


def analyze_domain(value: str, enabled_categories: list[str], threshold: int) -> Decision:
    domain = _domain_from_input(value)
    if not domain:
        return Decision("", "allow", None, None, 0, ["Alan adı çözümlenemedi"])
    if is_whitelisted(domain):
        return Decision(domain, "allow", None, None, 0, ["Beyaz listede izinli"])
    if "gambling" in enabled_categories and _matches_official_gambling_feed(domain):
        return Decision(
            domain,
            "block",
            "gambling",
            CATEGORY_LABELS["gambling"],
            100,
            ["official gambling domain feed match"],
        )
    if "adult" in enabled_categories and matches_adult_feed(domain):
        return Decision(
            domain,
            "block",
            "adult",
            CATEGORY_LABELS["adult"],
            100,
            ["curated adult domain feed match"],
        )
    for category in ("phishing", "malware"):
        if category in enabled_categories and matches_usom_feed(domain, category):
            return Decision(
                domain,
                "block",
                category,
                CATEGORY_LABELS[category],
                100,
                ["USOM official threat intelligence feed match"],
            )

    labels = domain.replace("-", ".").replace("_", ".").split(".")
    scores: dict[str, int] = {category: 0 for category in SIGNALS}
    matches: dict[str, list[str]] = {category: [] for category in SIGNALS}
    for category, words in SIGNALS.items():
        for word in words:
            if word in domain:
                matching_label = next((label for label in labels if word in label), "")
                if category == "gambling":
                    # Yüksek yakalama politikası: kumar sözlüğündeki her
                    # eşleşme doğrudan engel eşiğini aşar. Bu, "better" gibi
                    # yanlış pozitiflere de bilerek izin verir.
                    score, reason = 75, f"kumar anahtar kelimesi ({word})"
                elif category == "adult" and word in ADULT_HIGH_CONFIDENCE_SIGNALS:
                    score, reason = 75, f"yüksek güvenli yetişkin içerik sinyali ({word})"
                elif category == "adult":
                    score, reason = 35, f"belirsiz yetişkin içerik sinyali ({word})"
                else:
                    score, reason = _signal_score(matching_label, word)
                scores[category] += score
                matches[category].append(reason)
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
