from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from .views import CrimeAggregateView, CrimeViewSet

router = DefaultRouter()
router.register("crimes", CrimeViewSet, basename="crime")

urlpatterns = [
    path("schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path(
        "docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"
    ),
    # before the router so "aggregate" isn't read as a crime id
    path("crimes/aggregate/", CrimeAggregateView.as_view(), name="crime-aggregate"),
    path("", include(router.urls)),
]
