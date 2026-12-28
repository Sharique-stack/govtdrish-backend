"""Allowed values for the college data fields. Each value is its own label."""

OWNERSHIP_TYPES = ("Government", "Government-aided", "Private", "Public-private partnership")

INSTITUTION_TYPES = (
    "IIT", "NIT", "IIIT", "Other centrally funded institute", "Central university",
    "State university", "Deemed university", "Private university",
    "Affiliated college", "Standalone institute", "Medical college",
)

NIRF_LISTS = ("Engineering", "Management", "Medical", "Pharmacy", "Law", "University", "College")

FEE_PERIODS = ("per year", "per semester", "whole programme")

# What a CollegeFact can state. Each fact holds one value and the page it was read on.
FACT_KINDS = ("Phone", "Email", "Address", "Hostel", "Hostel fee", "NAAC grade")
NAAC_GRADES = ("A++", "A+", "A", "B++", "B+", "B", "C")

# The only terms under which a photo may be shown. The first four are free licences.
OPEN_LICENCES = ("CC BY", "CC BY-SA", "CC0", "Public domain")
PHOTO_LICENCES = OPEN_LICENCES + ("Permission from the college", "Our own photo")

COUNSELLINGS = ("JoSAA",)

QUOTAS = ("AI", "HS", "OS", "GO", "JK", "LA")

SEAT_TYPES = (
    "OPEN", "OPEN (PwD)", "EWS", "EWS (PwD)", "OBC-NCL", "OBC-NCL (PwD)",
    "SC", "SC (PwD)", "ST", "ST (PwD)",
)

GENDER_POOLS = ("Gender-Neutral", "Female-only")


def as_choices(values):
    return [(value, value) for value in values]
