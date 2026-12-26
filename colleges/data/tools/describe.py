"""Build a college description from sourced fields only; unknown facts drop their clause."""

TYPE_PHRASES = {
    "IIT": "Indian Institute of Technology",
    "NIT": "National Institute of Technology",
    "IIIT": "Indian Institute of Information Technology",
    "Other centrally funded institute": "centrally funded institute",
    "Central university": "central university",
    "State university": "state university",
    "Deemed university": "deemed university",
    "Private university": "private university",
    "Affiliated college": "college",
    "Standalone institute": "institute",
    "Medical college": "medical college",
}
# For these types the phrase alone does not say who runs the institution.
OWNERSHIP_PREFIXED = ("Affiliated college", "Standalone institute", "Medical college", "Deemed university")


def describe(name: str, institution_type: str, ownership_type: str, city: str, state: str,
             estd_year: int | None, primary_ranking: tuple[str, int, int] | None, district: str = "") -> str:
    """primary_ranking is (list, year, rank)."""
    phrase = TYPE_PHRASES.get(institution_type, "")
    if phrase and institution_type in OWNERSHIP_PREFIXED and ownership_type:
        phrase = f"{ownership_type.lower()} {phrase}"

    clause = ""
    if phrase:
        article = "an" if phrase[0].lower() in "aeiou" else "a"
        clause = f"{article} {phrase}"
    place = ", ".join(part for part in (city or (f"{district} district" if district else ""), state) if part)
    if place:
        clause = f"{clause} in {place}".strip()

    first = ""
    if clause:
        established = f", established in {estd_year}" if estd_year else ""
        first = f"{name} is {clause}{established}."
    elif estd_year:
        first = f"{name} was established in {estd_year}."

    sentences = [first] if first else []
    if primary_ranking:
        list_name, year, rank = primary_ranking
        subject = "It" if first else name
        sentences.append(f"{subject} is ranked {rank} in NIRF {list_name} {year}.")
    return " ".join(sentences)
