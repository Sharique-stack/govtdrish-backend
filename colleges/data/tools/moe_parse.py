"""One record of the Ministry of Education college list -> the fields the site keeps."""
import re

from places import canonical_state

ID_SUFFIX = re.compile(r"\s*\(Id:\s*([CU])-(\d+)\)\s*$")
TYPES = {
    "Affiliated College": "Affiliated college",
    "Constituent / University College": "",  # the site has no matching type
}


def _tidy(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip(" ,")
    return text.title() if text.isupper() else text


def _small_words(text: str) -> str:
    """Title-casing leaves 'Of' and 'And' capitalised; put the small words back."""
    return re.sub(r"(?<=\s)(Of|And|For|The|In)\b", lambda m: m.group(1).lower(), text)


def parse_record(record: dict):
    """A dict of name, college_id, university, state, district, institution_type; None if not a college."""
    kind = (record.get("college_type") or "").strip()
    if kind not in TYPES:
        return None  # recognised centres and off-campus centres are not colleges
    raw_name = record.get("college_name") or ""
    match = ID_SUFFIX.search(raw_name)
    plain = ID_SUFFIX.sub("", raw_name)
    name = _tidy(plain)
    if plain.strip(" ,").isupper():
        name = _small_words(name)
    state = canonical_state(_tidy(record.get("state_name") or ""))
    if not name or not state:
        return None
    return {
        "name": name,
        "college_id": int(match.group(2)) if match else 0,
        "university": _tidy(ID_SUFFIX.sub("", record.get("university_name") or "")),
        "state": state,
        "district": _tidy(record.get("district_name") or ""),
        "institution_type": TYPES[kind],
    }
