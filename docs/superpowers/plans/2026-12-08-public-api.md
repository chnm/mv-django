# Public Data API Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A read-only, versioned public API at `/api/v1/` serving crimes as JSON, CSV and GeoJSON, plus aggregates, reference endpoints, and an OpenAPI schema with a docs page.

**Architecture:** A new `api` Django app holds the serializers, viewsets, renderers and the aggregate view. One `CrimeSerializer` is the single source of truth; the CSV and GeoJSON renderers reshape its output. Filtering reuses `mapping_violence.filters.CrimeFilter` through `DjangoFilterBackend`.

**Tech Stack:** Django 5.2, djangorestframework, drf-spectacular, django-filter (already installed), Postgres, pytest-django.

**Spec:** `docs/superpowers/specs/2026-12-08-public-api-design.md`

## Global Constraints

- Read-only: every viewset is a `ReadOnlyModelViewSet` or a GET-only `APIView`.
- No serializer uses `fields = "__all__"`. These never appear in any response: `assigned_to`, `input_by`, `updated_by`, `import_batch`, `date_of_entry`, `status_logs`, `Person.notes`, `Witness.notes`, external identifiers, `ImportBatch`, `SourceDataset.contact_name`.
- All records are served, whatever their status; `status` is a public field and a filter.
- URLs live under `/api/v1/`. The existing `/api/locations.geojson`, `/api/persons/search/` and `/data/export.csv` are untouched.
- Join separator in CSV cells: `"; "`.
- Tests run on Postgres (`uv run pytest`); `q` search depends on `UNACCENT`.
- Pre-commit runs ruff, ruff-format, isort and djhtml. If hooks reformat files, re-`git add` them and commit again.

## Review Focus

1. **Crimes with no location or no city coordinates.** JSON gives `location: null` or null coords; GeoJSON skips them and counts them in `skipped_no_coordinates`; CSV leaves the cells blank. Pinned in Tasks 3 and 5.
2. **A crime matching a filter through two M2M rows** (two blades, or the same person as victim twice) appears once in JSON, CSV and the counts. Pinned in Tasks 2 and 6.
3. **Messy `year` values** (`""`, `"158?"`, `"1580-1581"`) don't crash `decade` or ordering; `decade` is `null`. Pinned in Task 6.
4. **Bad query params** (`group_by=password`, `page_size=abc`, `page_size=99999`) return 400 or get clamped, never a 500. Pinned in Tasks 3 and 6.
5. **Persons with blank names or no gender** serialize as `name: ""`, `gender: null` and count under a `null` gender group, without crashing. Pinned in Tasks 3 and 6.

---

### Task 1: Install DRF, scaffold `api` app, schema and docs URLs

**Files:**
- Modify: `pyproject.toml` (via `uv add djangorestframework drf-spectacular`)
- Modify: `config/settings.py` (INSTALLED_APPS, `REST_FRAMEWORK`, `SPECTACULAR_SETTINGS`, `GZipMiddleware` placed right after `SecurityMiddleware`)
- Modify: `config/urls.py` (add `path("api/v1/", include("api.urls"))` above the Wagtail catch-all)
- Create: `api/__init__.py`, `api/apps.py`, `api/urls.py`, `api/tests.py`

**Interfaces:**
- Produces: the `api.urls` module with a DRF `DefaultRouter` named `router`; URL names `api-schema` (`schema/`) and `api-docs` (`docs/`, Swagger UI).
- Produces: `REST_FRAMEWORK` defaults: `DEFAULT_SCHEMA_CLASS = "drf_spectacular.openapi.AutoSchema"`, `DEFAULT_FILTER_BACKENDS = ["django_filters.rest_framework.DjangoFilterBackend", "rest_framework.filters.OrderingFilter"]`, `DEFAULT_PERMISSION_CLASSES = ["rest_framework.permissions.AllowAny"]`, `DEFAULT_THROTTLE_CLASSES = ["rest_framework.throttling.AnonRateThrottle"]`, `DEFAULT_THROTTLE_RATES = {"anon": "60/min"}`.

- [ ] **Step 1: Write the failing tests** in `api/tests.py`:
  - `test_schema_endpoint_returns_openapi`: GET `reverse("api-schema")` → 200, and `b"openapi: 3"` is in the content.
  - `test_docs_page_renders`: GET `reverse("api-docs")` → 200.
- [ ] **Step 2:** Run `uv run pytest api/tests.py -v`. Expected: FAIL (`NoReverseMatch` / no module `api`).
- [ ] **Step 3:** Add the dependencies, settings, app and URLs as listed above. Set `SPECTACULAR_SETTINGS["TITLE"] = "Mapping Violence API"` and `"VERSION": "1.0.0"`. Write the description in Task 8.
- [ ] **Step 4:** Run `uv run pytest api/tests.py -v`. Expected: PASS. Then run `uv run pytest` and confirm nothing else broke (gzip, URL order).
- [ ] **Step 5: Commit** `feat(api): add DRF and drf-spectacular with /api/v1 schema and docs`

### Task 2: CrimeFilter fixes and new filters

**Files:**
- Modify: `mapping_violence/filters.py`
- Test: `mapping_violence/tests.py` (new `CrimeFilterTestCase`)

**Interfaces:**
- Produces: `CrimeFilter` gains `status = ChoiceFilter(choices=STATUS_CHOICES)` and `offense_category = ChoiceFilter(choices=<Crime.offense_category choices>)`, both added to `Meta.fields`.
- Produces: `weapon_category` and `weapon_subcategory` return distinct crimes (use `method=` filters that call `.filter(...).distinct()`).

- [ ] **Step 1: Write the failing tests:**
  - `test_weapon_category_no_duplicates`: one crime with two `blade` weapons; `CrimeFilter({"weapon_category": "blade"}, Crime.objects.all()).qs.count() == 1`.
  - `test_filter_by_status`: crimes with status `triage` and `done`; `{"status": "done"}` returns only the `done` one.
  - `test_filter_by_offense_category`: returns only crimes with the matching key.
- [ ] **Step 2:** Run `uv run pytest mapping_violence/tests.py -k CrimeFilterTestCase -v`. Expected: the duplicate test FAILS with count 2; the others FAIL as unknown filters (ignored → all rows returned).
- [ ] **Step 3:** Implement the three filter changes.
- [ ] **Step 4:** Run the same command. Expected: PASS. Also run `uv run pytest mapping_violence/` to confirm `/data/` tests still pass.
- [ ] **Step 5: Commit** `fix(filters): distinct weapon filters; add status and offense_category filters`

### Task 3: Crime serializer and JSON list/detail endpoints

**Files:**
- Create: `api/serializers.py`, `api/views.py`, `api/pagination.py`
- Modify: `api/urls.py` (register `crimes`)
- Test: `api/tests.py` (`CrimeEndpointTestCase`, plus a shared `make_crime(**overrides)` fixture helper in `api/tests.py` that builds a City → Location → Crime with 2 victims, 1 perpetrator, 2 weapons, 1 witness and 1 image)

**Interfaces:**
- Produces: `PersonStubSerializer` → `{id, name, gender}`. `name = str(person)`; `gender` is `None` when blank.
- Produces: `LocationInlineSerializer` → `{id, name, city, city_id, country, urban_rural, category, sestiere, street, landmark, current_name, description, latitude, longitude, precision}`. Coordinates are `float(effective_*)` or `None`; `precision` is `"precise"` if the location has its own lat/lng, else `"city"`; `urban_rural` defaults to `"unknown"`.
- Produces: `CrimeSerializer` (a `ModelSerializer` with explicit `fields`) with the exact field set in the spec's "Crime record (JSON)" section, including `witnesses` (`{person: PersonStub|null, claims}`), `images` (`{url, caption, order}`, where `url` is the absolute `image.url`), `historical_date` (`{edtf, start_date, end_date, certainty}` from `edtf_date` etc., or `null`), `url` (absolute URL from `reverse("crime_detail", args=[id])`), and `offense_category_label`.
- Produces: `crime_queryset() -> QuerySet[Crime]` in `api/views.py`, the single base queryset used by Tasks 4–6. It does `select_related("address__city", "judge", "connected_event", "historical_date")` and `prefetch_related("victim", "perpetrator", "weapon", "witnesses__name", "images")`, ordered `("year", "date", "id")`.
- Produces: `CrimeViewSet(ReadOnlyModelViewSet)` with `filterset_class = CrimeFilter`, `ordering_fields = ["date", "year", "number", "id"]`, and `pagination_class = CrimePagination`.
- Produces: `CrimePagination(PageNumberPagination)`: `page_size = 100`, `page_size_query_param = "page_size"`, `max_page_size = 1000`. `page_size=all` disables paging (override `paginate_queryset` to return `None`). A non-integer `page_size` falls back to the default.

- [ ] **Step 1: Write the failing tests:**
  - `test_list_returns_paginated_results`: GET `/api/v1/crimes/` → 200 with keys `count`, `next`, `previous`, `results`.
  - `test_record_shape`: `results[0]` has `victims` of length 2, each with `{"id", "name", "gender"}`; `weapons[0]` has keys `{"id", "name", "category", "subcategory"}`; `location["precision"] == "precise"`; `status` is present.
  - `test_forbidden_fields_absent`: for each of `assigned_to, input_by, updated_by, import_batch, date_of_entry, status_logs, notes`, the key is not in the serialized record or in any nested person, witness or location dict (walk the JSON recursively).
  - `test_city_fallback_coordinates`: a location with no coordinates in a city with coordinates gives the city's lat/lng and `precision == "city"`.
  - `test_null_location`: a crime with `address=None` gives `location is None` and no error.
  - `test_blank_person`: a person with all name fields blank and no gender serializes as `{"name": "", "gender": None}`.
  - `test_page_size_all`: create 3 crimes; `?page_size=all` returns all 3 with no pagination keys (a list or `results` of 3, whichever the implementation picks, matching the documentation).
  - `test_page_size_invalid_and_clamped`: `?page_size=abc` → 200 with 100 per page; `?page_size=99999` → 200 (clamped to 1000).
  - `test_query_count_constant`: `assertNumQueries(N)` holds with 1 crime and with 5 crimes (the same N for both).
  - `test_filters_match_crimefilter`: for `{"status": "done"}` and `{"weapon_category": "blade"}`, the set of IDs from the API equals `set(CrimeFilter(params, Crime.objects.all()).qs.values_list("id", flat=True))`.
- [ ] **Step 2:** Run `uv run pytest api/tests.py -k CrimeEndpointTestCase -v`. Expected: FAIL (404).
- [ ] **Step 3:** Implement the serializers, `crime_queryset`, `CrimePagination` and `CrimeViewSet`, and register `crimes` on the router.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat(api): crimes JSON list/detail endpoint`

### Task 4: CSV format for crimes

**Files:**
- Create: `api/renderers.py`
- Modify: `api/views.py` (add the renderer to `CrimeViewSet.renderer_classes`; bypass pagination when `request.accepted_renderer.format == "csv"`)
- Test: `api/tests.py` (`CrimeCSVTestCase`)

**Interfaces:**
- Consumes: the `CrimeSerializer` output dicts (Task 3).
- Produces: `flatten_crime(record: dict) -> dict[str, str]` in `api/renderers.py`, the only place nested data becomes columns.
- Produces: `CRIME_CSV_COLUMNS: list[str]`, a fixed column order. Scalars come first in serializer order, then `victim_names, victim_ids, victim_genders, perpetrator_names, perpetrator_ids, perpetrator_genders, weapon_names, weapon_ids, weapon_categories, location_id, location_name, city, city_id, country, latitude, longitude, precision, urban_rural, judge_id, judge_name, event_id, event_name, edtf, date_start, date_end, date_certainty, witness_names, witness_ids, image_urls`. Witness claims are not in the CSV.
- Produces: `CrimeCSVRenderer(BaseRenderer)` with `format = "csv"` and `media_type = "text/csv"`. It sets `Content-Disposition: attachment; filename="mapping-violence-crimes.csv"`.

- [ ] **Step 1: Write the failing tests:**
  - `test_csv_header_order`: the first row of `?format=csv` equals `CRIME_CSV_COLUMNS`.
  - `test_csv_joins`: the `victim_names` cell equals `"<name1>; <name2>"` in serializer order; the `offense_category` and `weapon_categories` columns are both present (both were missing from the old export).
  - `test_csv_unpaginated`: with 3 crimes and `?format=csv&page_size=1`, there are 3 data rows.
  - `test_csv_respects_filters`: `?format=csv&status=done` contains only `done` rows.
  - `test_csv_null_location`: a crime with no address gives empty `location_*` and coordinate cells.
- [ ] **Step 2:** Run `uv run pytest api/tests.py -k CrimeCSVTestCase -v`. Expected: FAIL (406 or 404 for an unknown format).
- [ ] **Step 3:** Implement `flatten_crime`, `CRIME_CSV_COLUMNS` and `CrimeCSVRenderer`, and wire them in.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat(api): CSV format for crimes`

### Task 5: GeoJSON format for crimes

**Files:**
- Modify: `api/renderers.py`, `api/views.py`
- Test: `api/tests.py` (`CrimeGeoJSONTestCase`)

**Interfaces:**
- Consumes: `CrimeSerializer` output (Task 3); the pagination bypass pattern (Task 4).
- Produces: `CrimeGeoJSONRenderer(BaseRenderer)` with `format = "geojson"` and `media_type = "application/geo+json"`. It outputs `{"type": "FeatureCollection", "skipped_no_coordinates": int, "features": [...]}`. Each feature is a `Point` with `coordinates [lng, lat]`, and `properties` is the record with `location.latitude` and `location.longitude` removed.

- [ ] **Step 1: Write the failing tests:**
  - `test_geojson_feature_per_crime`: 2 crimes at the same location give 2 features with identical coordinates.
  - `test_geojson_skips_no_coords`: one crime with no address and one at a location whose city also has no coords give `skipped_no_coordinates == 2`, with 0 features for them.
  - `test_geojson_coordinate_order`: `coordinates == [lng, lat]`.
- [ ] **Step 2:** Run `uv run pytest api/tests.py -k CrimeGeoJSONTestCase -v`. Expected: FAIL.
- [ ] **Step 3:** Implement and wire the renderer.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat(api): GeoJSON format for crimes`

### Task 6: Aggregate endpoint

**Files:**
- Create: `api/aggregates.py`
- Modify: `api/urls.py` (`crimes/aggregate/` path, registered **before** the router so it isn't read as a crime pk), `api/views.py`
- Test: `api/tests.py` (`AggregateTestCase`)

**Interfaces:**
- Consumes: `crime_queryset()` and `CrimeFilter`.
- Produces: `GROUP_BY_FIELDS: dict[str, str | Expression]`, mapping each allowed name to an ORM path or expression. The allowed names are `year, decade, offense_category, crime, weapon_category (weapon__weapon_category), weapon_subcategory, city (address__city__name), country (address__city__country), urban_rural (address__urban_rural), fatality, status, victim_gender (victim__gender), perpetrator_gender (perpetrator__gender)`. `decade` is a `Case/When` on `year__regex=r"^\d{4}$"` that gives `Concat(Left("year", 3), Value("0"))`, else `None`.
- Produces: `aggregate_crimes(qs: QuerySet[Crime], group_by: list[str]) -> list[dict]`. It returns `qs.values(*dims).annotate(count=Count("id", distinct=True)).order_by(*dims)`, with output keys renamed to the public names. Blank strings are normalized to `None`.
- Produces: `CrimeAggregateView(APIView)` (GET). It returns 400 `{"group_by": "..."}` when `group_by` is missing or contains a name outside `GROUP_BY_FIELDS`. It supports `?format=csv` with columns `group_by` names followed by `count`.

- [ ] **Step 1: Write the failing tests:**
  - `test_group_by_year`: 2 crimes in `"1580"` and 1 in `"1590"` give `[{"year": "1580", "count": 2}, {"year": "1590", "count": 1}]`.
  - `test_group_by_disallowed`: `?group_by=notes` → 400; a missing `group_by` → 400.
  - `test_decade_messy_years`: years `"1583"`, `"158?"` and `""` give `decade` values `"1580"`, `None` and `None` (the two `None` rows merge into `count: 2`).
  - `test_m2m_counts_once_per_value`: a crime with weapons `blade` and `blade` (two Weapon rows, same category) counts 1 under `blade`; a crime with `blade` and `firearm` counts 1 in each.
  - `test_gender_null_group`: a victim with no gender is counted under `victim_gender: None`.
  - `test_filters_apply`: `?group_by=status&status=done` returns only the `done` group.
  - `test_aggregate_csv`: `?group_by=year&format=csv` has the header `year,count`.
- [ ] **Step 2:** Run `uv run pytest api/tests.py -k AggregateTestCase -v`. Expected: FAIL (404).
- [ ] **Step 3:** Implement `GROUP_BY_FIELDS`, `aggregate_crimes` and `CrimeAggregateView`. Reuse `CrimeCSVRenderer` only if it fits naturally; otherwise use a small `csv.DictWriter` response.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat(api): crime aggregate endpoint`

### Task 7: Reference endpoints (persons, locations, weapons)

**Files:**
- Modify: `api/serializers.py`, `api/views.py`, `api/urls.py`
- Test: `api/tests.py` (`ReferenceEndpointTestCase`)

**Interfaces:**
- Consumes: `LocationInlineSerializer` (Task 3).
- Produces: `PersonSerializer` → `{id, name, first_name, last_name, given_name, honorific, gender, occupation, description, identifying_information, citizenship, nationality_ethnicity, repeat_offender, crime_count_as_victim, crime_count_as_perpetrator}`. The counts are annotations: `Count("crime_victim", distinct=True)` and `Count("crime_perpetrator", distinct=True)` (confirm the related names on `Crime.victim`/`perpetrator`).
- Produces: `PersonViewSet`, filterable by `q` (the same name fields as `person_search`).
- Produces: `LocationViewSet`, which uses `LocationInlineSerializer` plus `crime_count`.
- Produces: `WeaponViewSet` → `{id, name, definition, category, subcategory}`.
- All three use `CrimePagination`.

- [ ] **Step 1: Write the failing tests:**
  - `test_persons_list_and_counts`: a person who is a victim in 2 crimes has `crime_count_as_victim == 2`.
  - `test_persons_no_notes`: `"notes"` is not in any person record.
  - `test_persons_q`: `?q=<last_name>` returns that person only.
  - `test_locations_crime_count_and_precision`.
  - `test_weapons_shape`.
- [ ] **Step 2:** Run `uv run pytest api/tests.py -k ReferenceEndpointTestCase -v`. Expected: FAIL.
- [ ] **Step 3:** Implement and register `persons`, `locations` and `weapons`.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat(api): persons, locations, weapons reference endpoints`

### Task 8: Caching, docs text, schema validation, link from old docs

**Files:**
- Modify: `api/views.py` (wrap `list` on `CrimeViewSet` and `get` on `CrimeAggregateView` with `method_decorator(cache_page(60 * 5))`)
- Modify: `config/settings.py` (`SPECTACULAR_SETTINGS["DESCRIPTION"]`)
- Modify: the `api_docs.html` template: add a prominent link to `/api/v1/docs/`, leaving the old endpoints documented
- Modify: `CLAUDE.md` (URL table: add `/api/v1/...`; fix Crime → Weapon to M2M)
- Test: `api/tests.py`

**Interfaces:**
- `SPECTACULAR_SETTINGS["DESCRIPTION"]` is Markdown and must cover, in this order:
  1. What the data is (one paragraph).
  2. **Record status:** all records are included. `status` is one of `triage`, `assigned`, `needs_review` or `done`; filter `?status=done` for reviewed records only.
  3. **Formats:** `?format=json|csv|geojson`. CSV and GeoJSON are unpaginated, and `page_size=all` works for JSON.
  4. **Counting caveat:** aggregate groups over weapons or genders count a crime once per distinct value, so group totals can exceed the number of crimes.
  5. **Data gaps:** many records have a blank `crime` field or no weapon. Blanks are returned as `null`, not dropped.
  6. **License & citation:** the literal placeholder `**Data license: to be determined before public launch.**`, plus a pointer to `CITATION.cff`.
  7. Examples: one `curl` command, one `pandas.read_csv("…/api/v1/crimes/?format=csv")`, and one R `read.csv(...)`.

- [ ] **Step 1: Write the failing tests:**
  - `test_schema_validates`: `call_command("spectacular", "--validate", "--fail-on-warn", "--file", <tmp path>)` raises nothing.
  - `test_schema_lists_filters`: the generated schema for `/api/v1/crimes/` has a `status` query parameter and an `offense_category` query parameter.
  - `test_description_has_license_placeholder`: `"Data license: to be determined"` is in the schema content.
- [ ] **Step 2:** Run `uv run pytest api/tests.py -k "schema or description" -v`. Expected: the warnings test likely FAILS (custom views lack `extend_schema`), and the license test FAILS.
- [ ] **Step 3:** Add `@extend_schema` on `CrimeAggregateView` (the `group_by` param with an enum of `GROUP_BY_FIELDS` keys) and anywhere else spectacular warns. Add the description, the cache decorators, the template link and the CLAUDE.md edits.
- [ ] **Step 4:** Run `uv run pytest`. Expected: the whole suite PASSES. Then run `uv run ruff check . && uv run ruff format --check .`. Expected: clean.
- [ ] **Step 5: Commit** `feat(api): docs description, caching, schema validation`

---

## Out of scope (follow-ups from the spec)

- Pointing the map's `flatten()` at `/api/v1/crimes/?page_size=all`, then retiring `/api/locations.geojson`.
- Pointing `/data/export.csv` at the API CSV, or redirecting it.
- Choosing the data license (blocks public launch).
