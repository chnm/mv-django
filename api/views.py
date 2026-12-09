from rest_framework.renderers import BrowsableAPIRenderer, JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ReadOnlyModelViewSet

from mapping_violence.filters import CrimeFilter
from mapping_violence.models import Crime

from .aggregates import GROUP_BY_FIELDS, aggregate_crimes
from .pagination import CrimePagination
from .renderers import AggregateCSVRenderer, CrimeCSVRenderer, CrimeGeoJSONRenderer
from .serializers import CrimeSerializer


def crime_queryset():
    """The one base queryset for every crime endpoint (all statuses are public)."""
    return (
        Crime.objects.select_related(
            "address__city", "judge", "connected_event", "historical_date"
        )
        .prefetch_related(
            "victim", "perpetrator", "weapon", "witnesses__name", "images"
        )
        .order_by("year", "date", "id")
    )


class CrimeViewSet(ReadOnlyModelViewSet):
    serializer_class = CrimeSerializer
    filterset_class = CrimeFilter
    ordering_fields = ["date", "year", "number", "id"]
    pagination_class = CrimePagination
    renderer_classes = [
        JSONRenderer,
        BrowsableAPIRenderer,
        CrimeCSVRenderer,
        CrimeGeoJSONRenderer,
    ]
    unpaginated_formats = {"csv", "geojson"}

    def paginate_queryset(self, queryset):
        # file formats always return the full filtered set
        if self.request.accepted_renderer.format in self.unpaginated_formats:
            return None
        return super().paginate_queryset(queryset)

    def get_queryset(self):
        return crime_queryset()


class CrimeAggregateView(APIView):
    """Counts of crimes grouped by one or more dimensions, with crime filters."""

    renderer_classes = [JSONRenderer, BrowsableAPIRenderer, AggregateCSVRenderer]

    def get(self, request):
        group_by = [
            g.strip() for g in request.query_params.get("group_by", "").split(",")
        ]
        group_by = [g for g in group_by if g]
        unknown = [g for g in group_by if g not in GROUP_BY_FIELDS]
        if not group_by or unknown:
            return Response(
                {
                    "group_by": "Comma-separated list from: "
                    + ", ".join(GROUP_BY_FIELDS)
                },
                status=400,
            )
        crime_filter = CrimeFilter(request.query_params, queryset=Crime.objects.all())
        if not crime_filter.is_valid():
            return Response(crime_filter.errors, status=400)
        return Response(aggregate_crimes(crime_filter.qs, group_by))
