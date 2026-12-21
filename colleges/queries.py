"""Shared college querysets, so the list, detail, related and voice endpoints agree on order."""
from django.db.models import Exists, F, Min, OuterRef

from .models import College, Cutoff


def ranked_colleges(queryset=None):
    """Colleges with best_rank/has_cutoffs annotated, best rank first, unranked last, then by name."""
    if queryset is None:
        queryset = College.objects.all()
    return (
        queryset
        .annotate(
            best_rank=Min("rankings__rank"),
            has_cutoffs=Exists(Cutoff.objects.filter(college=OuterRef("pk"))),
        )
        .order_by(F("best_rank").asc(nulls_last=True), "name")
    )
