import pytest
from django.core.cache import caches


@pytest.fixture(autouse=True)
def _clear_cache():
    # list/aggregate responses and throttle counters live in the cache
    for cache in caches.all():
        cache.clear()
