def only_public_api(endpoints, **kwargs):
    """Keep the OpenAPI schema to /api/v1/ (Wagtail admin also uses DRF)."""
    return [e for e in endpoints if e[0].startswith("/api/v1/")]
