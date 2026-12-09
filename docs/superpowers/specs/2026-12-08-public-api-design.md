# Public Data API (Django REST Framework) — Design

Date: 2026-12-08
Status: approved 2026-12-08

## Intent

Make the Mapping Violence dataset usable outside the site. Two audiences:

1. **Researchers** pulling the data into their own tools (R, pandas, Excel, QGIS) to build their own charts and maps.
2. **Us**: the redesigned `/map/` page (branch `feat/map-redesign`) loads every case once and filters, counts and draws in the browser. It should read from this API instead of the hand-built `/api/locations.geojson`.

A machine-readable OpenAPI schema and a human docs page go with it, so agents and scripts can find and use the API without reading our code.

## Goals

- One flat, filterable list of crimes, available as JSON, CSV and GeoJSON.
- Aggregate counts grouped by chosen dimensions, with the same filters.
- Small reference endpoints (persons, locations, weapons) so IDs in a crime row lead somewhere.
- An OpenAPI 3 schema plus an interactive docs page, replacing the static `api_docs.html`.
- Filtering that behaves exactly like `/data/`, because both use `CrimeFilter`. (Today's map GeoJSON view has its own hand-written filters that differ slightly: `location` overrides `city`, `fatality=on`, no person-name fallback. The map's results may shift a little when it moves to the API. That's accepted.)
- Every crime fetched with a fixed number of queries, whatever the result size (no per-location or per-row queries).

## Non-goals

- Write access: the API is read-only, with no POST/PUT/DELETE.
- API keys, accounts or auth for reading.
- Rebuilding the map frontend. The map branch owns `flatten()` in `theme/static/js/map.js`; this work only provides what it reads.
- Changing the CMS, admin or import pipeline.
- GraphQL, websockets, streaming.

## Anti-goals (a failure even if it works)

- Exposing staff and internal fields: `assigned_to`, `input_by`, `updated_by`, `import_batch`, `date_of_entry`, `StatusLog`, `Person.notes`, `ExternalPersonIdentifier`, `ImportBatch`, `SourceDataset.contact_name`. Every serializer lists its fields explicitly; `fields = "__all__"` is never used.
- The JSON, CSV and GeoJSON formats disagreeing about what a crime contains.
- Filter params on the API that mean something different from the same params on `/data/`.
- An unversioned URL that researchers cite and we later break.

## Decisions made in conversation

- **Record visibility:** the API serves **all** records, whatever their workflow status. `status` is a public field and a filter param (`?status=done`). The user may revisit this after feedback, so the rule should live in one place (the base queryset). Decided 2026-12-08.
- **Approach A** (below): one crimes endpoint, shaped by format.
- **Audiences:** researchers plus our own map.

## Approaches considered

**A. One crimes endpoint, shaped by format (chosen).** `/api/v1/crimes/` with one serializer and one queryset. JSON is nested, CSV is flattened from the same data, and GeoJSON wraps the same rows as points. Aggregates and reference endpoints sit beside it. The formats can't drift apart; the cost is a custom CSV flattener and a GeoJSON renderer.

**B. Separate endpoints per shape** (`/crimes/flat/`, `/crimes/nested/`, `/crimes/geojson/`). Each is simpler on its own, but there are three serializers to keep in sync. That drift is exactly what happened between today's GeoJSON view and the CSV export. Rejected.

**C. Add DRF beside the existing views.** Leave `/api/locations.geojson` and `/data/export.csv` as they are. This is the least work now, but it keeps the ~480-query GeoJSON view and the duplicated filter logic. Rejected.

## Design

### Dependencies

- `djangorestframework`
- `drf-spectacular` (schema and docs UI, using its bundled Swagger UI and Redoc from a CDN or the sidecar package; builder's choice)
- `django-filter` is already installed, and `CrimeFilter` is reused through `DjangoFilterBackend`.

### URLs (all under `/api/v1/`)

| Path | What it returns |
|------|-----------------|
| `crimes/` | Paginated crime list. `?format=json` (default), `csv` or `geojson` |
| `crimes/<id>/` | One crime, same nested shape |
| `crimes/aggregate/` | Counts grouped by `group_by` dimensions, with the same filters as `crimes/` |
| `persons/`, `persons/<id>/` | Person reference data |
| `locations/`, `locations/<id>/` | Locations with effective coordinates and precision |
| `weapons/` | Weapon list with category and subcategory |
| `schema/` | OpenAPI 3 schema (YAML/JSON) |
| `docs/` | Interactive docs (Swagger UI or Redoc) |

Today's `/api/locations.geojson`, `/api/persons/search/` and `/data/export.csv` stay as they are in this work. Retiring `locations.geojson` is a follow-up once the map branch has switched over. `/api/docs/` should redirect to or link to `/api/v1/docs/`.

### Crime record (JSON)

Fields, grouped (the builder confirms exact names against `Crime`):

- **Identity:** `id`, `number`, `url` (link to the `/crime/<id>/` page), `status`
- **Offense:** `crime` (free text), `offense_category` (choice key) plus `offense_category_label`, `description_of_case`
- **Date:** `date` (ISO or null), `year`, `month`, `day`, `day_of_week`, `time`, `time_of_day`, `liturgical_occasion`, plus `historical_date` as `{edtf, start_date, end_date, certainty}` or null (`edtf` is read from `HistoricalDate.edtf_date`)
- **Legal:** `court`, `court_classification`, `trial_phase`, `arbitration`, `sentence`, `sentence_in_absentia`, `sentence_enforced`, `pardoned`, `convicted`, `accord`, `accord_date`, `judge` (person stub or null)
- **Outcome:** `fatality`, `violence_caused_death`
- **People:** `victims` and `perpetrators` as lists of person stubs `{id, name, gender}`, plus `victim_description`, `assailant_description`, `motive`, `relationship`
- **Weapons:** `weapons` as a list of `{id, name, category, subcategory}` (← `weapon_category`, `weapon_subcategory`)
- **Location (inlined):** these are output names, and some map to differently named model fields: `category` ← `Location.category_of_space`, `country` ← `City.country`. `location` as `{id, name, city, city_id, country, urban_rural, category, sestiere, street, landmark, current_name, latitude, longitude, precision}`. Here `latitude`/`longitude` are the effective coordinates (falling back to the city), and `precision` is `precise` or `city`. Plus the crime's own `sestiere` and `description_of_location`.
- **Event:** `connected_event` as `{id, name, event_type}` or null
- **Source:** `source`, `archival_location`, `reference`
- **Witnesses:** `witnesses` as a list of `{person: stub or null, claims}` (Witness `notes` is excluded)
- **Images:** `images` as a list of `{url, caption, order}`
- **Location extras:** `location.description` ← `Location.description_of_location`

These are already public on `/crime/<id>/`, so they belong in v1 (decided 2026-12-08). CSV flattens them as `witness_names`, `witness_ids`, `image_urls`, joined with `"; "`; witness claims stay JSON-only.

Person "name" means `str(Person)`.

**Map compatibility:** the map branch's `flatten()` exists only as uncommitted work and expects GeoJSON grouped by location. Moving it to one record per crime is a rewrite on the map side, not a drop-in. The field set covers everything it reads. The map can derive `victim_gender` and `perpetrator_gender` (first person with a recorded gender, otherwise `U`) and the first weapon itself. Full lists let it filter on all people and weapons and add per-person "N other cases" links.

### CSV (`?format=csv`)

One row per crime. Nested data is flattened:

- `victims` → `victim_names` (`"; "`-joined), `victim_ids` (`"; "`-joined), `victim_genders`; the same for perpetrators
- `weapons` → `weapon_names`, `weapon_ids`, `weapon_categories`
- `location` → `location_id`, `location_name`, `city`, `city_id`, `country`, `latitude`, `longitude`, `precision`, and so on
- `judge` → `judge_id`, `judge_name`; `connected_event` → `event_id`, `event_name`
- `historical_date` → `edtf`, `date_start`, `date_end`, `date_certainty`

The CSV is driven by the same serializer output, so a new field shows up in both formats. Column order is fixed and documented. The response is unpaginated (the full filtered set, streamed) with a download filename such as `mapping-violence-crimes.csv`.

`offense_category` and `weapon_category` are included (they are missing from today's export).

### GeoJSON (`?format=geojson`)

A `FeatureCollection` with one `Point` feature per crime at its effective coordinates. `properties` is the JSON record without `location.latitude`/`longitude`. Crimes without coordinates are left out, and the count left out is given in a top-level `"skipped_no_coordinates"` member. Like CSV, it is unpaginated.

### Pagination

- JSON: page-number pagination with a default of 100 per page and `page_size` up to 1000. `page_size=all` returns everything in one response (about 4.5k crimes today). The map uses this.
- CSV and GeoJSON: always the full filtered set.

### Filters

`CrimeFilter` as it stands: `q`, `number`, `country`, `city`, `location`, `crime_type`, `person`, `year_from`, `year_to`, `fatality`, `weapon_category`, `weapon_subcategory`, `urban_rural`. Add `status` (a choice filter) and `offense_category`. `/data/` gains the same two filters for free, which is fine.

**Bug fix in scope:** `weapon_category`/`weapon_subcategory` join the M2M `weapon` table without `.distinct()`, so a crime with two matching weapons is returned twice. Add `.distinct()` in `CrimeFilter` (this also fixes `/data/`). The test asserting "same IDs as `CrimeFilter`" compares sets of distinct IDs.

Ordering: `?ordering=` on `date`, `year`, `number`, `id`. The default is `year, date, id` for stable paging.

### Aggregates (`crimes/aggregate/`)

- `group_by` is a comma-separated list from this allowlist: `year`, `decade`, `offense_category`, `crime`, `weapon_category`, `weapon_subcategory`, `city`, `country`, `urban_rural`, `fatality`, `status`, `victim_gender`, `perpetrator_gender`. Anything else returns 400.
- It applies every crime filter first.
- It returns `[{"year": "1580", "weapon_category": "blade", "count": 12}, ...]`, also available as `?format=csv`.
- M2M dimensions (weapons, person genders) count a crime once per distinct value, so totals across groups can exceed the crime count. The docs page must say so.
- `year` is a text field. `decade` is derived only from clean 4-digit years; anything else gives `decade: null`. Year filters keep `CrimeFilter`'s current string comparison (builder: check real `year` values first and flag anything that isn't 4 digits).
- Gender groups count each distinct recorded gender once per crime, with no gender recorded as `null`. This intentionally differs from the map's "first gender, otherwise U" colouring rule, and the docs page explains it. (My call: the aggregate should reflect all people, not a display shortcut.)
- Blank and null values come back as `null` and are not dropped. Gaps are real data (1,854 of 4,456 mapped cases have a blank `crime`, and 3,319 have no weapon).

### Reference endpoints

- **persons:** `id`, `name`, `first_name`, `last_name`, `given_name`, `honorific`, `gender`, `occupation`, `description`, `identifying_information`, `citizenship`, `nationality_ethnicity`, `repeat_offender`, plus `crime_count_as_victim` and `crime_count_as_perpetrator`. Filter by `q` (name). Never `notes` or external IDs.
- **locations:** the same shape as the inlined crime location, plus `crime_count`.
- **weapons:** `id`, `name`, `definition`, `category`, `subcategory`.

### Cross-cutting

- **Query budget:** the crime list uses `select_related` (address, address__city, judge, connected_event, historical_date) and `prefetch_related` (victim, perpetrator, weapon). Each format runs a constant number of queries. Tests assert this with `assertNumQueries` at two different result sizes.
- **Throttling:** DRF's `AnonRateThrottle` at a level close to today's 60/min per IP, with the rate in settings.
- **Caching:** a short (5-minute) cache on list, aggregate and GeoJSON responses, the same as today's GeoJSON.
- **Compression:** add `django.middleware.gzip.GZipMiddleware` (the `page_size=all` JSON is several MB raw).
- **CORS:** not needed at first (the map is same-origin, and scripts don't need CORS). Add `django-cors-headers` only if someone asks to call it from another site's browser JS.
- **Renderers:** JSON and the browsable API (helpful for researchers), plus the custom CSV and GeoJSON renderers.
- **Data license:** not decided yet. The repo `LICENSE` (MIT) covers code, and `CITATION.cff` describes the software. The docs page carries a clearly marked placeholder for the data license and citation. **Choosing the data license blocks public launch, not building.**
- **Docs page:** drf-spectacular's UI at `/api/v1/docs/`, with a short written intro covering what the data is, the citation and license notes, that `status` exists and what its values mean, the M2M counting caveat, the data-gap note, and example `curl` and pandas/R snippets. The schema includes every filter param with a description.

### Where code goes

A new `api` app (or `mapping_violence/api/` package; builder's call) holding the serializers, viewsets, renderers, aggregate view and urls. `config/urls.py` includes it at `api/v1/`. Today's `mapping_violence/api.py` (`person_search`) stays where it is.

### Testing

Run on Postgres (as the test settings already do; `q` search depends on `UNACCENT`):

- Each format returns the documented fields and no forbidden ones (an explicit test that names the anti-goal fields).
- Filters give the same IDs as `CrimeFilter` on the same params.
- Query counts stay constant across result sizes.
- Aggregate: allowlist enforcement, null groups, M2M counting.
- CSV: header order, the `"; "` joins, `page_size` ignored.
- GeoJSON: coordinate fallback, the skipped count.
- The schema endpoint builds without warnings (`spectacular --validate --fail-on-warn`).

## Left to the builder

- The exact package location (new app or package).
- Swagger UI or Redoc, or both; CDN or sidecar.
- The renderer implementation details, and whether to stream CSV.
- The exact throttle rate and cache key details.
- The ordering of CSV columns, as long as it is fixed and documented.

## Follow-ups (not this work)

- Point the map branch's `flatten()` at `/api/v1/crimes/?page_size=all`, then retire `/api/locations.geojson`.
- Point `/data/export.csv` at the API CSV, or redirect it.
- Update CLAUDE.md (the Crime↔Weapon relationship is M2M, not FK, plus the new API URLs).
- Revisit record visibility if feedback asks for `done`-only.
