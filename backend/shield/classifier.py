"""FamSecur açıklanabilir alan adı karar motoru.

İlk deneme sürümünün deposundaki (isaergisi/famsecur-prototype) DNS karar
motorunun web API'ye uyarlanmış sürümüdür. Her karar; kategori, 0-100 risk
puanı ve okunabilir gerekçelerle birlikte döner. Böylece ebeveyn bir engelin nedenini görebilir ve
yanlış kararları beyaz listeyle düzeltebilir.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

CATEGORY_LABELS = {
    "gambling": "Kumar / bahis",
    "adult": "Yetişkin içerik",
    "drugs": "Uyuşturucu",
    "phishing": "Oltalama / dolandırıcılık",
    "malware": "Zararlı yazılım",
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
    # Adında "bet", "bahis" veya "casino" geçmeyen Türk bahis markaları. Aralık 2026'da HaGeZi listesindeki
    # numaralı aynalardan sinyallere yakalanmayan ~120 kaydın hepsi bu iki markaya aitti (5201casibom.com,
    # meritking3201.com); 1 milyonluk popüler site listesinde meşru bir eşleşmeleri yok.
    "casibom", "meritking",
)

# Tek başına güçlü yetişkin içerik göstergesi olan terimler ve özellikle talep
# edilen yaygın Türkçe alan adı/marka parçaları doğrudan eşik üstüne çıkar.
ADULT_HIGH_CONFIDENCE_SIGNALS = (
    "porn", "porno", "xxx", "adult", "sexcam", "erotic", "erotik", "nude",
    "naked", "hentai", "camgirl", "fetish", "bdsm", "nsfw", "gangbang",
    "masturb", "orgasm", "hardcore", "striptease", "blowjob", "sakso",
    "seks", "bosal", "azgin", "azmak", "milf", "sikis", "sikmek",
    "7dk", "doeda", "badtv", "yetiskin", "cinsel",
    # Türkçe "ifşa" (sızdırılmış görüntü) sitelerinin numaralı aynaları: turkifsa31.lat, ifsatube65.lat.
    # Açık listelerdeki ve popüler site listesindeki ~80 eşleşmenin tamamı yetişkin içerikti.
    "turkifsa", "ifsatube",
)

# Bu parçalar masum adlarda da görülebilir. Tek başına 35 puan üretir; ikinci
# bir yetişkin sinyaliyle birlikte engel eşiğine ulaşır veya doğrulanmış domain
# beslemesindeki kayıt üzerinden 100 puan alır.
# "ifsa" İngilizce adların içinde de geçer (gifsandthelike, aifsabroad), bu yüzden tek başına engellemez.
ADULT_AMBIGUOUS_SIGNALS = (
    "sex", "teen", "31", "arzu", "webcam", "escort", "mature", "swinger", "ifsa",
)
ADULT_SIGNALS = ADULT_HIGH_CONFIDENCE_SIGNALS + ADULT_AMBIGUOUS_SIGNALS

# "escort" tek başına belirsizdir (Ford Escort, Escorts traktör, McDonald's "escort kids"). Türkçe bir
# bağlamla, yani "bayan"/"kiz" ya da bir il veya büyük ilçe adıyla birlikte geçtiğinde Türkiye'deki ilan
# sitelerine özgüdür (atasehirescortbayan.com, ankaraescorthot.com) ve yüksek güvenli sinyal sayılır.
# Dört harften kısa adlar (van, muş, rize...) başka kelimelerin içinde de geçtiği için listede yok.
ESCORT_TURKISH_CONTEXT = (
    "bayan", "kiz",
    # İller
    "adana", "adiyaman", "afyon", "aksaray", "amasya", "ankara", "antalya", "ardahan", "artvin", "aydin",
    "balikesir", "bartin", "batman", "bayburt", "bilecik", "bingol", "bitlis", "burdur", "bursa", "canakkale",
    "cankiri", "corum", "denizli", "diyarbakir", "duzce", "edirne", "elazig", "erzincan", "erzurum", "eskisehir",
    "gaziantep", "antep", "giresun", "gumushane", "hakkari", "hatay", "igdir", "isparta", "istanbul", "izmir",
    "maras", "karabuk", "karaman", "kastamonu", "kayseri", "kilis", "kirikkale", "kirklareli", "kirsehir",
    "kocaeli", "konya", "kutahya", "malatya", "manisa", "mardin", "mersin", "mugla", "nevsehir", "nigde",
    "osmaniye", "sakarya", "samsun", "sanliurfa", "siirt", "sinop", "sirnak", "sivas", "tekirdag", "tokat",
    "trabzon", "tunceli", "yalova", "yozgat", "zonguldak",
    # Büyük ilçe ve semtler
    "atasehir", "avcilar", "bagcilar", "bahcelievler", "bakirkoy", "besiktas", "beylikduzu", "beyoglu",
    "esenyurt", "fatih", "halkali", "kadikoy", "kartal", "maltepe", "mecidiyekoy", "pendik", "sariyer",
    "sirinevler", "sisli", "taksim", "umraniye", "uskudar", "gebze", "izmit", "cankaya", "eryaman",
    "etimesgut", "kecioren", "sincan", "bornova", "karsiyaka", "nilufer", "osmangazi", "seyhan", "cukurova",
    "mezitli", "kepez", "muratpasa", "konyaalti", "alanya", "bodrum", "fethiye", "marmaris", "kusadasi",
    "cesme", "didim", "corlu",
)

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

# Yönetim panelinde bu dosyanın bağlı olduğu tehdit kaynağının adı.
OFFICIAL_SOURCE_NAME = "Resmî Kumar Alan Adı Havuzu"
OFFICIAL_GAMBLING_FEED = Path(__file__).with_name("feeds") / "poland_official_gambling_domains_20260723.txt"
ALL_CATEGORIES = tuple(CATEGORY_LABELS)


@lru_cache(maxsize=1)
def official_gambling_domains() -> frozenset[str]:
    """Sürümlenmiş resmî kumar alan adı havuzunu bir kez belleğe alır."""
    try:
        return frozenset(
            line.strip().lower()
            for line in OFFICIAL_GAMBLING_FEED.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        )
    except OSError:
        # Besleme dosyası yoksa sözcüksel sinyal katmanı çalışmaya devam eder.
        return frozenset()


def normalize_domain(value: str) -> str:
    """Kullanıcı girdisini (URL veya alan adı) yalın, küçük harfli alan adına çevirir."""
    value = (value or "").strip().lower()
    if "://" in value:
        value = urlparse(value).hostname or ""
    else:
        value = value.split("/", 1)[0].split(":", 1)[0]
    return value.rstrip(".")


def domain_suffixes(domain: str) -> list[str]:
    """``a.b.example.com`` için ``[a.b.example.com, b.example.com, example.com, com]``."""
    parts = domain.split(".")
    return [".".join(parts[i:]) for i in range(len(parts))]


def matches_any(domain: str, entries) -> bool:
    """Tam alan adı veya alt alan adı eşleşmesi (benzer adları yanlışlıkla eşleştirmez)."""
    if not isinstance(entries, (set, frozenset)):
        entries = set(entries)
    return any(suffix in entries for suffix in domain_suffixes(domain))


@dataclass(frozen=True)
class Decision:
    domain: str
    action: str
    category: str | None
    category_label: str | None
    score: int
    reasons: list[str] = field(default_factory=list)
    # Kararın dayanağı: threat_list, official_list, signals, whitelist, none veya device_off.
    source: str = "none"

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _signal_score(label: str, word: str) -> tuple[int, str]:
    """Bir alan adı parçası ile sinyal kelimesi eşleşmesinin puanı ve gerekçesi."""
    if label.count(word) >= 2:
        return 80, f"riskli bir kelime adında birden fazla kez geçiyor ({word} × {label.count(word)})"
    if label == word:
        return 75, f"adında riskli bir kelime var ({word})"
    if label.startswith(word):
        suffix = label[len(word):]
        if suffix.isalnum() and any(char.isdigit() for char in suffix):
            return 75, f"riskli kelimeye sayı eklenmiş, sık adres değiştiren sitelere özgü ({label})"
    if label.endswith(word):
        prefix = label[: -len(word)]
        if prefix.isalnum() and any(char.isdigit() for char in prefix):
            return 75, f"riskli kelimeye sayı eklenmiş, sık adres değiştiren sitelere özgü ({label})"
    return 35, f"adında riskli olabilecek bir kelime var ({word})"


def analyze_domain(
    value: str,
    enabled_categories: list[str] | tuple[str, ...] = ALL_CATEGORIES,
    threshold: int = 70,
    whitelist: list[str] | tuple[str, ...] = (),
    blocked_domains: dict[str, str] | None = None,
) -> Decision:
    """Bir alan adı için izin/engel kararı üretir.

    ``blocked_domains``: yöneticinin tehdit kaynaklarına eklediği ek alan adları
    (alan adı -> kategori).
    """
    domain = normalize_domain(value)
    if not domain or "." not in domain:
        return Decision(domain, "allow", None, None, 0, ["geçerli bir alan adı bulunamadı"])
    if whitelist and matches_any(domain, whitelist):
        return Decision(domain, "allow", None, None, 0, ["beyaz listenizde izinli"], "whitelist")

    if blocked_domains:
        for suffix in domain_suffixes(domain):
            category = blocked_domains.get(suffix)
            if category and category in enabled_categories:
                return Decision(
                    domain, "block", category, CATEGORY_LABELS[category], 100,
                    [f"güvenilir bir tehdit listesinde kayıtlı ({suffix})"], "threat_list",
                )

    if "gambling" in enabled_categories and matches_any(domain, official_gambling_domains()):
        return Decision(
            domain, "block", "gambling", CATEGORY_LABELS["gambling"], 100,
            ["resmî yasa dışı kumar sicilinde kayıtlı"], "official_list",
        )

    labels = domain.replace("-", ".").replace("_", ".").split(".")
    scores: dict[str, int] = {category: 0 for category in SIGNALS}
    matches: dict[str, list[str]] = {category: [] for category in SIGNALS}
    for category, words in SIGNALS.items():
        for word in dict.fromkeys(words):
            if word not in domain:
                continue
            matching_label = next((label for label in labels if word in label), "")
            if category == "gambling":
                # Yüksek yakalama politikası: kumar sözlüğündeki her eşleşme
                # doğrudan engel eşiğini aşar ("better" gibi yanlış pozitifler
                # beyaz listeyle düzeltilir).
                score, reason = 75, f"adında kumar/bahis kelimesi var ({word})"
            elif category == "adult" and word in ADULT_HIGH_CONFIDENCE_SIGNALS:
                score, reason = 75, f"adında açıkça yetişkin içeriğe işaret eden bir kelime var ({word})"
            elif category == "adult":
                score, reason = 35, f"adında yetişkin içeriğe işaret edebilecek bir kelime var ({word})"
            else:
                score, reason = _signal_score(matching_label, word)
            scores[category] += score
            matches[category].append(reason)

    if "escort" in domain:
        context = next((word for word in ESCORT_TURKISH_CONTEXT if word in domain), None)
        if context:
            # Belirsiz "escort" (35) + Türkçe bağlam (40) = yüksek güvenli bir kelimeyle aynı puan (75).
            scores["adult"] += 40
            matches["adult"].append(f"adında Türkçe ilan kalıbıyla birlikte \"escort\" geçiyor (escort + {context})")

    tld = domain.rsplit(".", 1)[-1]
    if tld in RISKY_TLDS:
        for category in scores:
            if scores[category]:
                scores[category] += 12
                matches[category].append(f"riskli sitelerde sık görülen bir uzantı (.{tld})")
    if len(domain) > 55 or domain.count("-") >= 4:
        for category in scores:
            if scores[category]:
                scores[category] += 8
                matches[category].append("alışılmadık derecede uzun veya çok tireli bir ad")

    category = max(scores, key=scores.get)
    score = min(scores[category], 100)
    if not score:
        return Decision(domain, "allow", None, None, 0, ["adında veya listelerde risk işareti bulunamadı"])
    action = "block" if score >= threshold and category in enabled_categories else "allow"
    reasons = matches[category]
    if action == "allow" and category not in enabled_categories:
        reasons = reasons + ["bu kategori koruma ayarlarınızda kapalı"]
    elif action == "allow":
        reasons = reasons + [f"risk puanı koruma seviyenizin altında ({score} < {threshold})"]
    return Decision(domain, action, category, CATEGORY_LABELS[category], score, reasons, "signals")
