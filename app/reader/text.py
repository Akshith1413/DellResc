"""Normalising, language detection and masking. Nothing here leaves the process."""
import re
import unicodedata

INDIC_DIGITS = {ord(c): str(i) for block in ("०१२३४५६७८९", "௦௧௨௩௪௫௬௭௮௯") for i, c in enumerate(block)}


def clean(text: str) -> str:
    """Readable form: digits in ASCII, invisible characters gone, spacing tidy. Case is kept."""
    text = unicodedata.normalize("NFC", text or "").translate(INDIC_DIGITS)
    text = re.sub(r"[\u200b-\u200f\ufeff\u2060]", "", text).replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", text).strip()


def fold(text: str) -> str:
    """Matching form. NFKD-free on purpose: splitting Indic vowel signs would break the word lists."""
    return clean(text).lower().replace("ज़", "ज़").replace("फ़", "फ़").replace("ड़", "ड़")


HINGLISH = set("""hai hain haan haa nahi nahin nhi nai kal parso parson aaj abhi subah dopahar shaam sham raat bhai bhaiya
bhejo bhej bhejna bhejdo dena dedo kar karo karna karwa karta karti kiya kya kyun kyon kaun mujhe mera
meri mere main mai mein hum tum aap aapka ghar pata galat sahi theek thik chahiye wapas paas saamne samne
ke ki ka ko se tha thi hoon hun ho hoga raha rahi rahe jao jaana lao aao aa jaldi baad pehle phir toh
lunga lungi dunga nakad paisa paise batao accha achha acha bekaar bakwas pagal dimaag mat band wala wale
yahan wahan kaise kitna itna bilkul ji kripya kijiye dijiye somwar mangalwar budhwar guruwar shukrawar
shaniwar itwar raviwar koi yeh ye woh wo aur lekin magar makaan""".split())
TANGLISH = set("""naalaiku naalaikku nalaiku naalai nalai innaiku innaikku inniku venum vendam venam anuppunga vaanga
varunga kaalai kaalaila maalai maalaila sayangalam mathiyam illa illai aama aamam seri enna eppo enga
panna pannunga kudunga nga sollunga veetla veedu mugavari thappu""".split())
ENGLISH = set("""the is are was were i you my me it this that please deliver delivery send come want need not no yes
tomorrow today morning evening afternoon address wrong correct order cancel pay online can will would
have has to in at on and or for with after before day call when what where who why how ordered never
don't do did house near return give thanks hello hi missing full monday tuesday wednesday thursday friday
saturday sunday works good fine nobody came home""".split())


def language_of(text: str, current: str) -> str:
    """The language to answer in. Messages with no signal ("ok", "560038", "STOP") keep the current one."""
    if len(re.findall(r"[\u0b80-\u0bff]", text)) >= 2:
        return "ta"
    if len(re.findall(r"[\u0900-\u097f]", text)) >= 2:
        return "hi"
    words = re.findall(r"[a-z']+", fold(text))
    hinglish, tanglish = sum(w in HINGLISH for w in words), sum(w in TANGLISH for w in words)
    english = sum(w in ENGLISH for w in words)
    if tanglish and tanglish >= hinglish:
        return "ta"
    if hinglish and hinglish >= english * 0.6:
        return "hinglish"
    if current == "en" or english < 2:
        return current
    return "en"


_INTRODUCES = re.compile(r"\b(my name is|this is|i am|i'm|mera naam|main|en peyar)\s+(?-i:[A-Z])\w+(?:\s+(?-i:[A-Z])\w+)?", re.IGNORECASE)


def mask(text: str, known: tuple[str, ...] = ()) -> str:
    """Replace anything that could identify a person or a place before it goes to a model."""
    out = clean(text)
    for value in sorted(filter(None, known), key=len, reverse=True):
        for part in {value, *(p for p in value.split() if len(p) > 2)}:
            out = re.sub(rf"(?<!\w){re.escape(part)}(?!\w)", "[NAME]", out, flags=re.IGNORECASE)
    out = _INTRODUCES.sub(lambda m: f"{m[1]} [NAME]", out)
    out = re.sub(r"\S+@\S+", "[EMAIL]", out)
    out = re.sub(r"https?://\S+", "[LINK]", out)
    out = re.sub(r"\+?\d[\d\s-]{7,}\d", "[PHONE]", out)
    # A number of three or more digits, or one tied to a letter or slash, is a house, flat or pincode.
    out = re.sub(r"\b[A-Za-z]?-?\d+[/-]\w+|\b[A-Za-z]-?\d+\b|\b\d{3,}\b", "[NUMBER]", out)
    out = re.sub(r"(?i)\b(flat|house|plot|door|room|h\.?\s?no|no|sector|lane|block|gali|street|phase|floor)"
                 r"\.?\s*(no\.?|number)?\s*\d+\w*", r"\1 [NUMBER]", out)
    return out
