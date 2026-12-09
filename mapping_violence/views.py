import csv

from django.db.models import Q
from django.http import JsonResponse, QueryDict, StreamingHttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django_ratelimit.decorators import ratelimit
from django_tables2 import RequestConfig

from content.models import HomePageContent, ProjectPerson
from mapping_violence.context_helpers import get_filter_context
from mapping_violence.filters import CrimeFilter
from mapping_violence.models import Crime
from mapping_violence.tables import TOGGLEABLE_COLUMNS, CrimeTable


def index(request):
    # Get active home page content
    home_content = HomePageContent.objects.filter(is_active=True).first()

    # Get project team and advisory board members
    project_team = ProjectPerson.objects.filter(
        is_active=True, team_type="project_team"
    ).order_by("display_order", "name")

    advisory_board = ProjectPerson.objects.filter(
        is_active=True, team_type="advisory_board"
    ).order_by("display_order", "name")

    context = {
        "home_content": home_content,
        "project_team": project_team,
        "advisory_board": advisory_board,
    }

    return render(request, "index.html", context)


# Verb for the detail headline, by offense category.
HEADLINE_VERBS = {
    "homicide": "kills",
    "premeditated_homicide": "kills",
    "assault": "assaults",
    "sexual_offenses": "assaults",
    "insult": "insults",
    "abduction": "abducts",
}

# Query params that mean "the visitor came from a filtered/sorted results list".
RESULT_PARAMS = set(CrimeFilter.base_filters) | {"sort"}
PER_PAGE = 50


def join_names(people):
    names = [str(p) for p in people]
    if len(names) > 2:
        return f"{names[0]} and {len(names) - 1} others"
    return " and ".join(names)


def crime_headline(crime, perpetrators, victims):
    """'A kills B' when the record names both sides; else 'Homicide in Venice, 1560'."""
    verb = HEADLINE_VERBS.get(crime.offense_category) or (
        "kills" if crime.fatality else None
    )
    if perpetrators and victims and verb:
        if len(perpetrators) > 1:
            verb = verb[:-1]  # "kills" -> "kill"
        return f"{join_names(perpetrators)} {verb} {join_names(victims)}"
    city = crime.address.city if crime.address else None
    head = (
        (crime.crime[:1].upper() + crime.crime[1:]) if crime.crime else "Violent event"
    )
    if city:
        head += f" in {city.name}"
    if crime.year:
        head += f", {crime.year}"
    return head


def results_position(request, crime_pk):
    """Where this case sits in the data-table results the visitor came from.

    Returns None unless the URL carries table params (links from the table always
    carry `sort`).
    """
    params = request.GET.copy()
    params.pop("page", None)
    if not RESULT_PARAMS & set(params):
        return None
    table = CrimeTable(CrimeFilter(params, queryset=Crime.objects.all()).qs)
    RequestConfig(request, paginate=False).configure(table)
    ids = list(table.data.data.values_list("pk", flat=True))
    qs = params.urlencode()
    ctx = {"total": len(ids), "qs": qs, "back_qs": qs}
    if crime_pk not in ids:
        return ctx
    i = ids.index(crime_pk)
    back = params.copy()
    back["page"] = i // PER_PAGE + 1
    ctx.update(
        index=i + 1,
        prev_pk=ids[i - 1] if i > 0 else None,
        next_pk=ids[i + 1] if i + 1 < len(ids) else None,
        back_qs=back.urlencode(),
    )
    return ctx


def person_cards(people, role):
    return [
        {
            "person": p,
            "role": role,
            "pronoun": {"M": "him", "F": "her"}.get(p.gender, "this person"),
            "count": Crime.objects.filter(Q(victim=p) | Q(perpetrator=p))
            .distinct()
            .count(),
        }
        for p in people
    ]


def crime_detail(request, crime_id):
    """Display detailed information about a specific crime"""
    crime = get_object_or_404(
        Crime.objects.select_related(
            "address", "address__city", "connected_event", "judge"
        ).prefetch_related("victim", "perpetrator", "weapon", "witnesses", "images"),
        pk=crime_id,
    )
    perpetrators = list(crime.perpetrator.all())
    victims = list(crime.victim.all())
    location = crime.address
    city = location.city if location else None

    related_base = (
        Crime.objects.exclude(pk=crime.pk)
        .select_related("address__city")
        .prefetch_related("victim", "perpetrator", "weapon")
    )
    related_tabs = []
    person_pks = [p.pk for p in perpetrators + victims]
    if person_pks:
        related_tabs.append(
            {
                "label": "Same people",
                "crimes": related_base.filter(
                    Q(victim__in=person_pks) | Q(perpetrator__in=person_pks)
                )
                .distinct()
                .order_by("year", "pk")[:10],
            }
        )
    if city and len(crime.year) == 4 and crime.year.isdigit():
        decade = crime.year[:3]
        related_tabs.append(
            {
                "label": f"{city.name}, {decade}0s",
                "crimes": related_base.filter(
                    address__city=city, year__startswith=decade
                ).order_by("year", "pk")[:10],
            }
        )
    related_tabs = [t for t in related_tabs if t["crimes"]]

    context = {
        "crime": crime,
        "headline": crime_headline(crime, perpetrators, victims),
        "people": person_cards(perpetrators, "Perpetrator")
        + person_cards(victims, "Victim"),
        "weapons": list(crime.weapon.all()),
        "city": city,
        "exact_place": bool(location and location.latitude and location.longitude),
        "outcomes": [
            ("Fatal", crime.fatality),
            ("Convicted", crime.convicted),
            ("Sentence enforced", crime.sentence_enforced),
            ("In contumacia", crime.sentence_in_absentia),
            ("Pardoned", crime.pardoned),
            ("Arbitration", crime.arbitration),
        ],
        "related_tabs": related_tabs,
        "results": results_position(request, crime.pk),
        "permalink": request.build_absolute_uri(
            reverse("crime_detail", args=[crime.pk])
        ),
    }
    return render(request, "crimes/detail.html", context)


# Data-table params the map page also understands (see locations/map.html).
MAP_PARAMS = ("q", "year_from", "year_to", "city")


def crime_list(request):
    """Display a data table of all crimes with filtering"""
    crimes = Crime.objects.select_related("address", "address__city").prefetch_related(
        "victim", "perpetrator"
    )
    crime_filter = CrimeFilter(request.GET, queryset=crimes)

    # Count undated records as if they were kept, so the divider can offer them back.
    undated_hidden = request.GET.get("undated") == "false"
    if undated_hidden:
        kept = request.GET.copy()
        kept.pop("undated")
        undated_count = (
            CrimeFilter(kept, queryset=Crime.objects.all()).qs.filter(year="").count()
        )
    else:
        undated_count = crime_filter.qs.filter(year="").count()

    table = CrimeTable(crime_filter.qs)
    RequestConfig(request, paginate={"per_page": PER_PAGE}).configure(table)
    sort = request.GET.get("sort") or "year"
    context_params = request.GET.copy()
    context_params.pop("page", None)
    context_params["sort"] = sort
    table.context_qs = context_params.urlencode()

    export_params = request.GET.copy()
    for key in ("page", "sort"):
        export_params.pop(key, None)
    map_params = QueryDict(mutable=True)
    for key in MAP_PARAMS:
        if request.GET.get(key):
            map_params[key] = request.GET[key]

    context = {
        "table": table,
        "filter": crime_filter,
        "sort": sort,
        "sort_choices": [
            ("year", "Year, oldest first"),
            ("-year", "Year, newest first"),
            ("case", "Case, lowest first"),
            ("-case", "Case, highest first"),
            ("crime", "Crime type, A–Z"),
        ],
        "q": request.GET.get("q", ""),
        "active_filters": sum(
            1
            for key in CrimeFilter.base_filters
            if key not in ("q", "undated") and request.GET.get(key)
        ),
        "undated_count": undated_count,
        "undated_hidden": undated_hidden,
        "show_undated_divider": sort in ("year", "-year") and not undated_hidden,
        "export_qs": export_params.urlencode(),
        "map_qs": map_params.urlencode(),
        "toggleable_columns": TOGGLEABLE_COLUMNS,
    }
    context.update(get_filter_context())

    return render(request, "crimes/list.html", context)


class Echo:
    """Pseudo-buffer for StreamingHttpResponse with csv.writer."""

    def write(self, value):
        return value


@ratelimit(key="ip", rate="10/m", method="GET", block=True)
def crime_export_csv(request):
    """Export filtered crimes as a CSV download."""
    crimes = (
        Crime.objects.select_related("address", "address__city", "connected_event")
        .prefetch_related("victim", "perpetrator", "weapon")
        .order_by("-date", "-year")
    )
    crime_filter = CrimeFilter(request.GET, queryset=crimes)
    queryset = crime_filter.qs

    columns = [
        ("Database ID", lambda c: c.pk),
        ("Number", lambda c: c.number),
        ("Crime", lambda c: c.crime),
        ("Description of Case", lambda c: c.description_of_case),
        ("Court", lambda c: c.court),
        ("Court_Classification", lambda c: c.court_classification),
        ("Trial_Phase", lambda c: c.trial_phase),
        ("Arbitration (Y/N)", lambda c: "Y" if c.arbitration else "N"),
        ("Sentence", lambda c: c.sentence),
        ("Convicted", lambda c: "Y" if c.convicted else "N"),
        (
            "Sentence_Enforced (Y/N)",
            lambda c: "Y" if c.sentence_enforced else "N",
        ),
        ("Date (Modern Format)", lambda c: str(c.date) if c.date else ""),
        ("Year", lambda c: c.year),
        ("Month", lambda c: c.month),
        ("Day", lambda c: c.day),
        ("Day_of_week", lambda c: c.day_of_week),
        ("Time", lambda c: c.time),
        (
            "Connected_Event",
            lambda c: str(c.connected_event) if c.connected_event else "",
        ),
        ("City", lambda c: c.address.city.name if c.address and c.address.city else ""),
        ("Location", lambda c: c.address.name if c.address else ""),
        (
            "Category of Space",
            lambda c: c.address.category_of_space if c.address else "",
        ),
        (
            "Description_of_Location",
            lambda c: c.address.description_of_location if c.address else "",
        ),
        ("Victim_Name", lambda c: "; ".join(str(v) for v in c.victim.all())),
        (
            "Victim_Gender",
            lambda c: "; ".join(v.gender for v in c.victim.all() if v.gender),
        ),
        (
            "Victim_Occupation",
            lambda c: "; ".join(v.occupation for v in c.victim.all() if v.occupation),
        ),
        ("Assailant_Name", lambda c: "; ".join(str(p) for p in c.perpetrator.all())),
        (
            "Assailant_Gender",
            lambda c: "; ".join(p.gender for p in c.perpetrator.all() if p.gender),
        ),
        ("Victim_Description", lambda c: c.victim_description),
        ("Assailant_Description", lambda c: c.assailant_description),
        ("Motive", lambda c: c.motive),
        ("Relationship", lambda c: c.relationship),
        ("Type_of_Weapon", lambda c: "; ".join(str(w) for w in c.weapon.all())),
        ("Description of Location", lambda c: c.description_of_location),
        ("Fatality (Y/N)", lambda c: "Y" if c.fatality else "N"),
        ("Archival Location", lambda c: c.archival_location),
        ("Reference", lambda c: c.reference),
    ]

    def rows():
        yield [col[0] for col in columns]
        for crime in queryset.iterator(chunk_size=500):
            yield [col[1](crime) for col in columns]

    pseudo_buffer = Echo()
    writer = csv.writer(pseudo_buffer)
    response = StreamingHttpResponse(
        (writer.writerow(row) for row in rows()),
        content_type="text/csv",
    )
    response["Content-Disposition"] = 'attachment; filename="mapping_violence_data.csv"'
    return response


def health(request):
    return JsonResponse({"status": "ok", "code": 200})
