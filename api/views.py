from rest_framework.renderers import BrowsableAPIRenderer, JSONRenderer
from rest_framework.viewsets import ReadOnlyModelViewSet

from mapping_violence.filters import CrimeFilter
from mapping_violence.models import Crime

from .pagination import CrimePagination
from .renderers import CrimeCSVRenderer, CrimeGeoJSONRenderer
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
