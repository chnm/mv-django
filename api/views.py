import django_filters
from django.db.models import Count, Q
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.generics import GenericAPIView
from rest_framework.renderers import BrowsableAPIRenderer, JSONRenderer
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.viewsets import ReadOnlyModelViewSet

from locations.models import Location
from mapping_violence.filters import CrimeFilter
from mapping_violence.models import Crime, Person, Weapon

from .aggregates import GROUP_BY_FIELDS, aggregate_crimes
from .pagination import CrimePagination
from .renderers import AggregateCSVRenderer, CrimeCSVRenderer, CrimeGeoJSONRenderer
from .serializers import (
    CrimeSerializer,
    LocationSerializer,
    PersonSerializer,
    WeaponSerializer,
)
from .throttles import BulkRateThrottle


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


CACHE_SECONDS = 60 * 5


@method_decorator(cache_page(CACHE_SECONDS, cache="api"), name="list")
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
    throttle_classes = [AnonRateThrottle, BulkRateThrottle]

    def paginate_queryset(self, queryset):
        # file formats always return the full filtered set
        if self.request.accepted_renderer.format in self.unpaginated_formats:
            return None
        return super().paginate_queryset(queryset)

    def get_queryset(self):
        return crime_queryset()


@method_decorator(cache_page(CACHE_SECONDS, cache="api"), name="get")
class CrimeAggregateView(GenericAPIView):
    """Counts of crimes grouped by one or more dimensions, with crime filters."""

    queryset = Crime.objects.all()
    filterset_class = CrimeFilter
    filter_backends = [DjangoFilterBackend]
    pagination_class = None
    renderer_classes = [JSONRenderer, BrowsableAPIRenderer, AggregateCSVRenderer]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "group_by",
                OpenApiTypes.STR,
                required=True,
                description="Comma-separated dimensions, any of: "
                + ", ".join(GROUP_BY_FIELDS),
            ),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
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
        return Response(
            aggregate_crimes(self.filter_queryset(self.get_queryset()), group_by)
        )


class PersonFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="filter_q", label="Name contains")

    class Meta:
        model = Person
        fields = ["q", "gender"]

    def filter_q(self, queryset, name, value):
        return queryset.filter(
            Q(first_name__icontains=value)
            | Q(last_name__icontains=value)
            | Q(given_name__icontains=value)
        )


class PersonViewSet(ReadOnlyModelViewSet):
    serializer_class = PersonSerializer
    filterset_class = PersonFilter
    pagination_class = CrimePagination
    queryset = Person.objects.annotate(
        crime_count_as_victim=Count("crime_victim", distinct=True),
        crime_count_as_perpetrator=Count("crime_perpetrator", distinct=True),
    ).order_by("last_name", "first_name", "id")


class LocationViewSet(ReadOnlyModelViewSet):
    serializer_class = LocationSerializer
    pagination_class = CrimePagination
    filterset_fields = ["city", "urban_rural"]
    queryset = (
        Location.objects.select_related("city")
        .annotate(crime_count=Count("crime", distinct=True))
        .order_by("city__name", "name", "id")
    )


class WeaponViewSet(ReadOnlyModelViewSet):
    serializer_class = WeaponSerializer
    pagination_class = CrimePagination
    filterset_fields = ["weapon_category"]
    queryset = Weapon.objects.order_by("name", "id")
