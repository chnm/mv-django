from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import TemplateView
from django.views.static import serve
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.documents import urls as wagtaildocs_urls

from content.views import download_blog_post_markdown
from locations.views import locations_geojson, map_view
from mapping_violence.api import person_search
from mapping_violence.views import (
    crime_detail,
    crime_export_csv,
    crime_list,
    health,
    index,
)

urlpatterns = [
    path("", index, name="index"),
    path("map/", map_view, name="map"),
    path("data/", crime_list, name="crime_list"),
    path("data/export.csv", crime_export_csv, name="crime_export_csv"),
    path(
        "api/docs/",
        TemplateView.as_view(template_name="api_docs.html"),
        name="api_docs",
    ),
    path(
        "robots.txt",
        TemplateView.as_view(template_name="robots.txt", content_type="text/plain"),
    ),
    path(
        "llms.txt",
        TemplateView.as_view(
            template_name="llms.txt", content_type="text/markdown; charset=utf-8"
        ),
    ),
    path("api/v1/", include("api.urls")),
    path("api/locations.geojson", locations_geojson, name="locations_geojson"),
    path("api/persons/search/", person_search, name="person_search"),
    path("crime/<int:crime_id>/", crime_detail, name="crime_detail"),
    path("admin/", admin.site.urls),
    path(
        "cms/download-markdown/<int:page_id>/",
        download_blog_post_markdown,
        name="download_blog_post_markdown",
    ),
    path("cms/", include(wagtailadmin_urls)),
    path("documents/", include(wagtaildocs_urls)),
    path("accounts/", include("django.contrib.auth.urls")),
    path("accounts/profile/", TemplateView.as_view(template_name="profile.html")),
    path("health/", health, name="health"),
    path("schema-viewer/", include("schema_viewer.urls")),
    # `static()` is a no-op without DEBUG; media on a volume is served by
    # Django in production too.
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    # Wagtail pages - must be last to act as catch-all
    path("", include(wagtail_urls)),
]

if settings.DEBUG_TOOLBAR:
    urlpatterns = [path("__debug__/", include("debug_toolbar.urls"))] + urlpatterns
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
