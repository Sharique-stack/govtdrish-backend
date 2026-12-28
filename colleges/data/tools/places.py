"""Small helpers for place names in the fetched lists: one spelling per state, and the town in an address."""
import re

STATES = (
    "Andaman and Nicobar Islands", "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chandigarh",
    "Chhattisgarh", "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jammu and Kashmir", "Jharkhand", "Karnataka", "Kerala", "Ladakh", "Lakshadweep",
    "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Puducherry",
    "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand",
    "West Bengal",
)
ALIASES = {
    "chattisgarh": "Chhattisgarh",
    "orissa": "Odisha",
    "pondicherry": "Puducherry",
    "uttaranchal": "Uttarakhand",
    "nct of delhi": "Delhi",
    "delhi nct": "Delhi",
    "dadra and nagar haveli": STATES[7],
    "daman and diu": STATES[7],
    "the dadra and nagar haveli and daman and diu": STATES[7],
}


def _key(text: str) -> str:
    return " ".join(re.sub(r"[^a-z ]", " ", text.lower().replace("&", " and ")).split())


_LOOKUP = {_key(name): name for name in STATES}
_LOOKUP.update(ALIASES)


def canonical_state(name: str) -> str:
    """The one spelling used on the site for a state; unknown names are only trimmed."""
    return _LOOKUP.get(_key(name), name.strip())


# Words that mark a street, a locality or a building rather than a town.
NOT_A_TOWN = {
    "road", "rd", "marg", "path", "street", "lane", "colony", "sector", "campus", "block", "post", "via",
    "near", "opp", "bypass", "highway", "phase", "enclave", "area", "chowk", "complex", "building", "floor",
    "plot", "nh", "institutional", "industrial", "tehsil", "tahsil", "taluk", "taluka", "mandal", "village",
    "extension", "layout", "india",
}
DISTRICT_MARKER = re.compile(r"(?:\b(?:[Dd]ist|DIST)|(?<=[a-z])Dist)(?:t|rict|TT|RICT)?\b\.?[\s:.,-]*")
STATE_KEYS = {_key(name) for name in STATES}
COMPASS = {"north", "south", "east", "west"}
REGIONS = {"btr"}  # Bodoland Territorial Region: larger than a town


def _strip_edge_names(text: str, names) -> str:
    """Remove a state or country name stuck to either end of the text."""
    for name in names:
        low = text.lower()
        if re.search(r"(?:^|[^A-Z])New Delhi$", text) and name == "Delhi":
            return "New Delhi"
        if low.endswith(name.lower()) and len(text) > len(name):
            text = text[: -len(name)]
        elif low.startswith(name.lower()) and len(text) > len(name):
            text = text[len(name):]
    return text.strip(" .-")


def city_from_address(address: str, state: str) -> str:
    """The town named at the end of an address, or "" when the end of it is not clearly a town."""
    state_name = canonical_state(state)
    parts = [part.strip(" .-") for part in re.split(r"[,;\n]", address or "")]
    parts = [part for part in parts if part]
    while parts and (re.fullmatch(r"[\d\s\-]+", parts[-1]) or _key(canonical_state(parts[-1])) == _key(state_name)
                     or _key(parts[-1]) in REGIONS):
        parts.pop()
    if not parts:
        return ""
    candidate = re.sub(r"\([^)]*\)", "", parts[-1])
    candidate = re.sub(r"[\s\-]*\d{5,6}$", "", candidate).strip(" .-")
    candidate = _strip_edge_names(candidate, (state_name, "India"))
    markers = list(DISTRICT_MARKER.finditer(candidate))
    if markers:  # keep the name after the last "Dist.", or before a trailing "District"
        after = candidate[markers[-1].end():].strip(" .-")
        candidate = after or candidate[: markers[-1].start()].strip(" .-")
    candidate = _strip_edge_names(candidate, (state_name, "India"))
    candidate = re.split(r"(?<=[a-z])(?=[A-Z])", candidate)[-1].strip(" .-")  # "Ajmer RoadJaipur" -> "Jaipur"
    words = candidate.split()
    half = len(words) // 2
    if len(words) % 2 == 0 and words[:half] == words[half:]:  # "Indore Indore"
        candidate = " ".join(words[:half])
    if _key(candidate) in COMPASS:  # "South Sikkim" is a district: see district_from_address
        return ""
    if _key(candidate) in STATE_KEYS or len(candidate.split()) > 3:
        return ""
    if not re.fullmatch(r"[A-Za-z][A-Za-z '-]{1,28}[A-Za-z]", candidate):
        return ""
    if set(re.findall(r"[a-z]+", candidate.lower())) & NOT_A_TOWN:
        return ""
    return candidate.title() if candidate.isupper() or candidate.islower() else candidate


def district_from_address(address: str, state: str) -> str:
    """The district when an address ends with one named after its state ("South Sikkim"), else ""."""
    name = re.escape(canonical_state(state))
    found = re.findall(rf"((?:North|South|East|West) {name})(?:{name})?[\s,.-]*(?:\d{{6}}|\([^)]*\))?[\s,.]*$", address or "")
    return found[-1] if found else ""


# A word in a university's own name -> the site stream it names. Nothing else is inferred.
NAME_STREAMS = (
    ("Engineering", r"engineering|technology|technological|technical"),
    ("Management", r"management|business"),
    ("Medical", r"medical|medicine|health sciences?"),
    ("Pharmacy", r"pharmacy|pharmaceutical\w*"),
    ("Law", r"law|legal"),
    ("Science", r"sciences?"),
    ("Commerce", r"commerce"),
    ("Arts", r"arts"),
    ("IT", r"information technology|computer\w*"),
    ("Hotel Management", r"hotel|hospitality"),
)


def streams_from_name(name: str) -> list:
    """Streams a university's name states outright ("Law University" -> Law); [] for a general name."""
    text = re.split(r"\(|\bformerly\b|\bnow known\b", name, flags=re.I)[0].lower()
    found = []
    for stream, words in NAME_STREAMS:
        subject = text.replace("health sciences", " ").replace("health science", " ") if stream == "Science" else text
        if re.search(rf"\b(?:{words})\b", subject):
            found.append(stream)
    return found


def find_pin(text: str) -> str:
    """The six-digit postal code in a text ("221 002" counts), or ""."""
    match = re.search(r"(?<!\d)(\d{3})\s?(\d{3})(?!\d)", text or "")
    return match.group(1) + match.group(2) if match else ""


def confirmed_city(address: str, pin: str, postal: dict) -> str:
    """A town named in the address that India Post also gives for the address's pin code.

    postal maps a pin to its post offices; a town counts only when it is that pin's district,
    division or region (never just a post-office or locality name). The town is returned as
    the address spells it, the last such place named in the address.
    """
    offices = postal.get(pin) or []
    if not pin or not offices:
        return ""
    places = set()
    for office in offices:
        for field in ("District", "Division", "Region"):
            value = re.sub(r"\bHQ\b", "", office.get(field) or "", flags=re.I)
            if value.strip():
                places.add(_key(value))
    parts = [p.strip(" .-") for p in re.split(r"[,;\n()/\-]", address or "")]
    for part in reversed(parts):
        words = _key(re.sub(r"\d+", " ", part))
        if not words or words in STATE_KEYS:
            continue
        if words in places:
            town = re.sub(r"\d+", "", part).strip(" .-")
            return town.title() if town.isupper() or town.islower() else town
    return ""


def pin_district(pin: str, postal: dict) -> str:
    """The district India Post gives for a pin code, when all its post offices agree; else ""."""
    districts = {(office.get("District") or "").strip() for office in postal.get(pin) or []}
    districts.discard("")
    return districts.pop() if len(districts) == 1 else ""
