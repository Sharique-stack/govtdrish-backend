"""Allowed values for the college data fields. Each value is its own label."""

OWNERSHIP_TYPES = ("Government", "Government-aided", "Private", "Public-private partnership")

INSTITUTION_TYPES = (
    "IIT", "NIT", "IIIT", "Other centrally funded institute", "Central university",
    "State university", "Deemed university", "Private university",
    "Affiliated college", "Standalone institute", "Medical college",
)

NIRF_LISTS = ("Engineering", "Management", "Medical", "Pharmacy", "Law", "University", "College")

FEE_PERIODS = ("per year", "per semester", "whole programme")

COUNSELLINGS = ("JoSAA",)

QUOTAS = ("AI", "HS", "OS", "GO", "JK", "LA")

SEAT_TYPES = (
    "OPEN", "OPEN (PwD)", "EWS", "EWS (PwD)", "OBC-NCL", "OBC-NCL (PwD)",
    "SC", "SC (PwD)", "ST", "ST (PwD)",
)

GENDER_POOLS = ("Gender-Neutral", "Female-only")


def as_choices(values):
    return [(value, value) for value in values]
