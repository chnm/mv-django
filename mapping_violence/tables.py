import django_tables2 as tables
from django.db.models import Case, IntegerField, Value, When
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe

from .models import Crime

EMPTY = mark_safe('<span class="nr" title="Not recorded">—</span>')

# Column keys the "Columns" menu can hide (CASE always stays).
TOGGLEABLE_COLUMNS = [
    ("year", "Year"),
    ("crime", "Crime type"),
    ("place", "Place"),
    ("perpetrators", "Perpetrator(s)"),
    ("victims", "Victim(s)"),
    ("outcome", "Outcome"),
    ("source", "Source"),
]


def person_html(person):
    """A person's name; 'Unknown' (the source names no one) is set in italics."""
    name = str(person)
    if name.strip().lower() == "unknown":
        return format_html('<i class="unknown">{}</i>', name)
    return format_html("{}", name)


def people_html(people, more_url):
    """Up to two names; beyond that, the first name and a '+ N more' link."""
    if not people:
        return EMPTY
    if len(people) <= 2:
        return format_html_join(", ", "{}", ((person_html(p),) for p in people))
    return format_html(
        '{} <a class="more" href="{}">+ {} more</a>',
        person_html(people[0]),
        more_url,
        len(people) - 1,
    )


def order_by_year(queryset, descending):
    """Dated records first (oldest or newest), undated records always last."""
    return queryset.annotate(
        undated=Case(
            When(year="", then=Value(1)), default=Value(0), output_field=IntegerField()
        )
    ).order_by("undated", "-year" if descending else "year", "pk")


def _col(key, **kwargs):
    return tables.Column(attrs={"cell": {"class": f"col-{key}"}}, **kwargs)


class CrimeTable(tables.Table):
    """The /data/ table. Case links carry `context_qs` so the detail page can page
    through the same results."""

    case = _col("case", accessor="pk", verbose_name="Case")
    year = _col("year", verbose_name="Year", empty_values=())
    crime = _col("crime", verbose_name="Crime type", empty_values=())
    place = _col(
        "place",
        accessor="address__city__name",
        verbose_name="Place",
        empty_values=(),
        orderable=False,
    )
    perpetrators = _col(
        "perpetrators",
        verbose_name="Perpetrator(s)",
        empty_values=(),
        orderable=False,
    )
    victims = _col(
        "victims", verbose_name="Victim(s)", empty_values=(), orderable=False
    )
    outcome = _col("outcome", verbose_name="Outcome", empty_values=(), orderable=False)
    source = _col("source", verbose_name="Source", empty_values=(), orderable=False)

    context_qs = ""

    class Meta:
        model = Crime
        template_name = "crimes/_table.html"
        fields = ()
        sequence = (
            "case",
            "year",
            "crime",
            "place",
            "perpetrators",
            "victims",
            "outcome",
            "source",
        )
        order_by = ("year",)
        attrs = {"class": "records-table", "id": "records-table"}
        per_page = 50

    def detail_url(self, record):
        url = reverse("crime_detail", args=[record.pk])
        return f"{url}?{self.context_qs}" if self.context_qs else url

    def order_year(self, queryset, is_descending):
        return order_by_year(queryset, is_descending), True

    def render_case(self, record):
        return format_html(
            '<a class="case-link" href="{}">{}</a>', self.detail_url(record), record.pk
        )

    def render_year(self, record):
        return record.year or EMPTY

    def render_crime(self, record):
        if not record.crime:
            return EMPTY
        return format_html(
            '<span class="cat-dot cat-dot--{}"></span>{}',
            record.offense_category or "none",
            record.crime[:1].upper() + record.crime[1:],
        )

    def render_place(self, record):
        loc = record.address
        if not loc or not loc.city:
            return EMPTY
        if loc.latitude and loc.longitude:
            return format_html(
                '<span class="place-icon place-icon--exact" title="Exact place: {}"></span>{}',
                loc.name,
                loc.city.name,
            )
        return format_html(
            '<span class="place-icon place-icon--city" title="City-level"></span>{}'
            ' <span class="muted">· city-level</span>',
            loc.city.name,
        )

    def render_perpetrators(self, record):
        return people_html(list(record.perpetrator.all()), self.detail_url(record))

    def render_victims(self, record):
        return people_html(list(record.victim.all()), self.detail_url(record))

    def render_outcome(self, record):
        return (
            format_html('<span class="pill-fatal">Fatal</span>')
            if record.fatality
            else EMPTY
        )

    def render_source(self, record):
        ref = record.reference or record.archival_location
        return format_html('<code title="{}">{}</code>', ref, ref) if ref else EMPTY
