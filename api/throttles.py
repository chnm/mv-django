from rest_framework.throttling import AnonRateThrottle

BULK_FORMATS = {"csv", "geojson"}


def is_bulk_request(request) -> bool:
    """Full-dataset responses: CSV, GeoJSON or page_size=all (~6 MB, ~1 s each)."""
    return (
        request.query_params.get("format") in BULK_FORMATS
        or request.query_params.get("page_size") == "all"
    )


class BulkRateThrottle(AnonRateThrottle):
    """A separate, lower per-IP limit for full-dataset requests."""

    scope = "bulk"

    def allow_request(self, request, view):
        if not is_bulk_request(request):
            return True
        return super().allow_request(request, view)
