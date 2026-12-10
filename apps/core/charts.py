"""Turn (label, value) pairs into rows the dashboard chart templates can draw."""

from django.db.models import Count


def bar_rows(pairs):
    """Return rows with the bar length (% of the largest value) and share of the total."""
    pairs = list(pairs)
    total = sum(value for _, value in pairs)
    peak = max((value for _, value in pairs), default=0)
    return {
        "total": total,
        "rows": [
            {
                "label": label,
                "value": value,
                "length": round(value / peak * 100, 1) if peak else 0,
                "share": round(value / total * 100) if total else 0,
            }
            for label, value in pairs
        ],
    }


def choice_counts(queryset, field, choices, sort=False):
    """Count a queryset by a choices field, keeping every choice (zeros included)."""
    counts = dict(queryset.values_list(field).annotate(n=Count("pk")))
    pairs = [(label, counts.get(value, 0)) for value, label in choices]
    if sort:
        pairs.sort(key=lambda pair: pair[1], reverse=True)
    return bar_rows(pairs)
