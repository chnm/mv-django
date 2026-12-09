import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _clear_cache():
    # list/aggregate responses and throttle counters live in the cache
    cache.clear()
