"""Pulls an address out of a chat message without sending it anywhere."""
import re
from dataclasses import dataclass

from .text import clean

# First three digits of each city's pincodes, for the cities in the pilot.
CITY_BY_PREFIX = {"400": "Mumbai", "110": "Delhi", "560": "Bengaluru", "500": "Hyderabad", "411": "Pune",
                  "600": "Chennai", "641": "Coimbatore", "226": "Lucknow", "800": "Patna", "302": "Jaipur"}
CITY_NAMES = r"mumbai|delhi|new delhi|bengaluru|bangalore|hyderabad|pune|chennai|coimbatore|lucknow|patna|jaipur"

_PIN_LABEL = (r"(?:pin\s*code|pincode|pin|zip|postal code|पिन\s*कोड|पिनकोड|पिन|பின்\s*கோடு|பின்கோடு|பின்)"
              r"\s*(?:is|no\.?|number|hai|है|:|-|=)*\s*")
_LABELLED_PIN = re.compile(_PIN_LABEL + r"(\d[\d ]{2,8}\d)(?!\d)", re.IGNORECASE)
_BARE_PIN = re.compile(r"(?<![\d/-])([1-9]\d{2} ?\d{3})(?![\d/-])")
_NEAR_MISS = re.compile(r"(?<![\d/-])(\d{5}|\d{7})(?![\d/-])")

_END = r"(?=\s*(?:,|\.(?:\s|$)|;|\bpin|पिन|பின்|\d{5,}|$))"
_LANDMARKS = [re.compile(p, re.IGNORECASE) for p in (
    r"(?:nearest\s+)?(?:landmark|लैंडमार्क|லேண்ட்மார்க்)\s*(?:is|hai|है|:|-)*\s*(?:near\s+|opposite\s+)?(.+?)(?:\s+(?:hai|है))?" + _END,
    r"\b(?:near(?:by)?(?: to)?|next to|opposite(?: to)?|opp\.?|behind|beside|close to|in front of)\s+(?:the\s+)?(.+?)" + _END,
    r"(?:^|,|\.\s)\s*([^,.]+?)\s+(?:ke\s+)?(?:paas|pass|samne|saamne|peeche|bagal)(?:\s+(?:mein|me|hai))?" + _END,
    r"(?:^|,|।|\.\s)\s*([^,।]+?)\s+के\s+(?:पास|सामने|पीछे|बगल)(?:\s+(?:में|है))*" + _END,
    r"(?:^|,|\.\s)\s*([^,]+?)\s+(?:அருகில்|எதிரில்|பக்கத்தில்|பின்னால்|அருகே)" + _END,
)]
_LEAD_IN = re.compile(
    r"^\W*(?:(?:yes|no|ok|okay|sorry|haan|हाँ|हां|ஆம்)\b[\s,.:]*)?(?:(?:the|my|our|new|correct|right|full|complete|actual|sahi|mera|naya|poora|pura|"
    r"delivery|मेरा|सही|नया|पूरा|என்|சரியான|புதிய|முழு)\s+)*(?:address|adress|addr|pata|पता|முகவரி)\s*"
    r"(?:is|hai|है|ye hai|yeh hai|यह है|:|-|=)*\s*|^\W*(?:it\s+is|it's|its|that is|ye hai|yeh hai|यह है|deliver (?:it )?(?:to|at)|"
    r"send (?:it )?to|i live (?:at|in)|main .{0,12}rehta hoon)\s+", re.IGNORECASE)
_HOUSE_LABEL = re.compile(
    r"^\W*(?:my\s+|the\s+)?(?:house|home|flat|door|h|ghar|makaan|मकान|घर|फ्लैट|வீட்டு|கதவு)\s*(?:ka\s+|का\s+)?(?:no\.?|number|num|नंबर|संख्या|எண்)\s*"
    r"(?:is|hai|है|:|-|=)*\s*(?=\S*\d)", re.IGNORECASE)
_COMPLAINT = re.compile(r"\b(wrong|incorrect|missing|galat|changed|shifted|moved|not correct|incomplete)\b|गलत|ग़लत|अधूरा|बदल|தவறு|மாறி|இல்லை", re.IGNORECASE)
_NO_LANDMARK = re.compile(r"\b(no|not any|without)\s+landmark\b|\blandmark\s+(nahi|nahin|nhi|none|no)\b|लैंडमार्क नहीं|லேண்ட்மார்க் இல்லை", re.IGNORECASE)
_FILLER = re.compile(r"\b(please|pls|thanks|thank you|deliver|there|hai|update|kar do|kardo|kijiye|address)\b|है|करें|कीजिए", re.IGNORECASE)


@dataclass
class AddressParts:
    line1: str = ""
    landmark: str = ""
    pincode: str = ""        # six digits
    bad_pincode: str = ""    # they clearly meant a pincode, but it cannot be one
    city: str = ""
    house_only: bool = False
    no_landmark: bool = False

    def __bool__(self):
        return bool(self.line1 or self.landmark or self.pincode or self.bad_pincode or self.no_landmark)


def parse(text: str, expecting: str = "") -> AddressParts:
    """`expecting` is what we just asked for (house, landmark, pincode), which settles short answers."""
    text, out = clean(text), AddressParts()
    text = _take_pincode(text, out, expecting)
    if _NO_LANDMARK.search(text) or (expecting == "landmark" and re.fullmatch(
            r"\W*(no|none|nothing|nahi|nahin|nhi|na|नहीं|इல்லை|இல்லை|illa|skip)(\s+(hai|है|landmark))?\W*", text, re.IGNORECASE)):
        out.no_landmark = True
        text = _NO_LANDMARK.sub("", text)
        if expecting == "landmark":
            return out
    for pattern in _LANDMARKS:
        m = pattern.search(text)
        if m and 2 <= len(m.group(1).strip()) <= 60:
            out.landmark = _tidy(_LEAD_IN.sub("", m.group(1)))
            text = text[:m.start()] + ("," if text[m.start():m.start() + 1] in ",." else "") + text[m.end():]
            break
    city = re.search(rf"(?:^|[\s,])({CITY_NAMES})\b", text, re.IGNORECASE)
    if city and (out.pincode or "," in text):
        out.city = {"bangalore": "Bengaluru", "new delhi": "Delhi"}.get(city[1].lower(), city[1].title())
        text = text[:city.start()] + text[city.end():]
    if expecting == "landmark" and not out.landmark:
        out.landmark = _tidy(text)
        return out
    out.line1 = _line1(text, out, expecting)
    return out


def _take_pincode(text: str, out: AddressParts, expecting: str) -> str:
    def cut(m):
        return (text[:m.start()] + " , " + text[m.end():]).strip()

    labelled = _LABELLED_PIN.search(text)
    if labelled:
        digits = labelled[1].replace(" ", "")
        if len(digits) == 6 and digits[0] != "0":
            out.pincode = digits
        else:
            out.bad_pincode = digits
        return cut(labelled)
    bare = _BARE_PIN.findall(text)
    if bare:
        # "not 400012, it is 400021": the last one is the correction.
        m = list(_BARE_PIN.finditer(text))[-1]
        out.pincode = m[1].replace(" ", "")
        return cut(m)
    m = _NEAR_MISS.search(text) or (re.search(r"(?<!\d)(\d{3,9})(?!\d)", text) if expecting == "pincode" else None)
    if m:
        out.bad_pincode = m[1]
        return cut(m)
    return text


def _line1(text: str, out: AddressParts, expecting: str) -> str:
    text = re.sub(r"\b(?:pin\s*code|pincode|pin)\b|पिन\s*कोड|பின்\s*கோடு", "", text, flags=re.IGNORECASE)
    sentences = re.split(r"(?<=[^\s\d.,]{3})[.!?।]\s+|।\s*|\n|:\s+(?=\S*\d)", text)
    keep = [s for s in sentences if s.strip() and not (_COMPLAINT.search(s) and not re.search(r"\d", s))]
    text = " ".join(keep)
    if _HOUSE_LABEL.match(text):
        text = _HOUSE_LABEL.sub("", text)
        out.house_only = "," not in text.strip(" ,.")
    for _ in range(2):
        text = _LEAD_IN.sub("", text)
    text = _tidy(text)
    if not re.search(r"\d", text) and not (expecting == "house" and len(text) > 5):
        return ""
    if expecting == "house" and "," not in text and len(text) <= 12:
        out.house_only = True
    if len(_FILLER.sub("", text).strip()) < 1:
        return ""
    return text


def _tidy(text: str) -> str:
    text = re.sub(r"\s*,[\s,]*", ", ", text)
    return text.strip(" ,.;:-।").strip()


def with_house(line1: str, house: str) -> str:
    """Put a new house number in front of the street we already have."""
    street = re.sub(r"^\W*(?:(?:flat|house|plot|door|h\.?\s?no\.?|no\.?)\s*)?[\w/-]*\d[\w/-]*\s*,?\s*", "", line1, flags=re.IGNORECASE)
    return f"{house}, {street}" if street else house
