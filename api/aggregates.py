from django.db.models import Case, CharField, Count, F, Q, Value, When
from django.db.models.functions import Concat, Left, NullIf


def _text(path):
    # blank strings and NULLs collapse into one null group
    return NullIf(F(path), Value(""))


GROUP_BY_FIELDS = {
    "year": _text("year"),
    # year is free text: only clean 4-digit years get a decade
    "decade": Case(
        When(Q(year__regex=r"^\d{4}$"), then=Concat(Left("year", 3), Value("0"))),
        default=None,
        output_field=CharField(),
    ),
    "offense_category": _text("offense_category"),
    "crime": _text("crime"),
    "weapon_category": _text("weapon__weapon_category"),
    "weapon_subcategory": _text("weapon__weapon_subcategory"),
    "city": _text("address__city__name"),
    "country": _text("address__city__country"),
    "urban_rural": _text("address__urban_rural"),
    "fatality": F("fatality"),
    "status": _text("status"),
    "victim_gender": _text("victim__gender"),
    "perpetrator_gender": _text("perpetrator__gender"),
}


def aggregate_crimes(qs, group_by: list[str]) -> list[dict]:
    """Count distinct crimes per combination of group_by values."""
    aliases = {f"g_{name}": GROUP_BY_FIELDS[name] for name in group_by}
    rows = (
        qs.order_by()
        .annotate(**aliases)
        .values(*aliases)
        .annotate(count=Count("id", distinct=True))
        .order_by(*(F(a).asc(nulls_last=True) for a in aliases))
    )
    return [{**{a[2:]: row[a] for a in aliases}, "count": row["count"]} for row in rows]
