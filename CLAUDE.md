# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

All Python commands run through `uv run`. All make targets are wrappers around these.

```bash
# Development server
make preview                        # uv run manage.py runserver

# Code quality (run before committing — pre-commit hooks enforce these)
uv run ruff check .                 # lint
uv run ruff format .                # format Python
uv run djhtml <file>                # format Django templates

# Tests
uv run pytest                       # all tests
uv run pytest mapping_violence/     # single app
uv run pytest -k "test_name"        # single test

# Database
make mm                             # makemigrations
make migrate                        # migrate
make fixtures                       # load weapon_types.json seed data

# CSS: hand-written, no build step. Edit theme/static/css/*.css directly.
```

Pre-commit hooks run ruff, ruff-format, isort, and djhtml automatically. When hooks reformat files on the first attempt, re-`git add` the modified files and commit again.

## Architecture

**Mapping Violence** is a Django 5.1+ research application for documenting patterns of early modern violence (Venice and surrounding regions, 16th–17th centuries). It combines a structured crime database with a CMS for project content.

### Apps

| App | Purpose |
|-----|---------|
| `mapping_violence` | Core domain — Crime records, Person, Weapon, Event, Witness models; views for crime list/detail and home page |
| `locations` | Geographic hierarchy — City → Location with coordinate fallback; GeoJSON API for the map |
| `historical_dates` | EDTF-based uncertain date handling; provides `HistoricalDateField` used in Crime, Event, Witness |
| `content` | Wagtail CMS — `HomePageContent` snippet, `ProjectPerson` snippet (team/advisory board), `GeneralPage` StreamField pages |
| `api` | Public read-only DRF API at `/api/v1/` — one `CrimeSerializer` feeds JSON, CSV (`renderers.flatten_crime`) and GeoJSON; aggregates in `aggregates.py`; docs text in `description.md` |
| `config` | Django settings, root URL conf, allauth adapter (signup disabled; invite-only) |
| `theme` | Hand-written CSS (`static/css/base.css`, `prose.css`, `pages/*.css`) and app templates |

### Key model relationships

```
Crime
  ├── victim        (M2M → Person)
  ├── perpetrator   (M2M → Person)
  ├── judge         (FK  → Person)
  ├── location      (FK  → Location → City)
  ├── weapon        (M2M → Weapon)
  ├── connected_event (FK → Event)
  └── historical_date (FK → HistoricalDate)   # uncertain dates via EDTF

Person ←→ Person  (M2M through PersonRelation → PersonRelationType)

Location
  ├── city (FK → City)
  └── effective_latitude/longitude  # property: falls back to City coords if blank
```

`Crime` tracks both a standard `DateField` and a `HistoricalDateField` for cases where dates are uncertain or approximate. The `HistoricalDate` model stores an EDTF string and computes `start_date`/`end_date`/`certainty` on save.

### URL structure

```
/                        → home page (HomePageContent + ProjectPerson snippets)
/map/                    → Leaflet map with floating filter/display panels and clustering
/api/v1/                 → public DRF API (api app): crimes (?format=json|csv|geojson),
                           crimes/aggregate/?group_by=…, persons, locations, weapons
/api/v1/schema/, docs/   → OpenAPI schema (drf-spectacular) and Swagger UI
/robots.txt, /llms.txt   → crawler rules and LLM-oriented site summary (theme/templates/)
/api/locations.geojson   → GeoJSON endpoint (filtered by country, city, crime_type, year, weapon_category)
/data/                   → paginated crime table (CrimeFilter + CrimeTable)
/data/export.csv         → CSV download of filtered crime data (respects all CrimeFilter params)
/crime/<id>/             → crime detail page
/admin/                  → Django Unfold admin
/cms/                    → Wagtail admin
/api/docs/               → API documentation page (public endpoints reference)
/schema-viewer/          → django-schema-viewer (interactive DB schema docs)
/<path>/                 → Wagtail catch-all pages
```

### Admin

Uses **django-unfold** (not stock Django admin). `CrimeAdmin` extends `ImportExportModelAdmin` for CSV import/export via custom resource widgets (`PersonWidget`, `WeaponWidget`, etc. in `mapping_violence/resources.py`) that do `get_or_create` lookups by name. The `input_by` / `updated_by` fields on `Crime` are auto-populated from `request.user` in `save_model`.

### Map frontend

`/map/` uses Leaflet with vanilla JavaScript (no Alpine.js). Features: floating filter panel (top-left), display options panel, Leaflet.markercluster with toggle, bubble sizing (sqrt scale, small on top), light/dark basemap toggle, and a slide-out case sidebar (right). Filter state (country, city, crime type, weapon category, year range, color-by mode) is persisted to URL query params via `history.replaceState`. The GeoJSON endpoint returns per-crime data including `fatality`, `victim_gender`, and `perpetrator_gender` for client-side color-by rendering.

### Data loading

Bulk data comes in via CSV import through the Django admin (CrimeAdmin import). Seed fixtures: `make fixtures` loads `fixtures/weapon_types.json`. Source CSVs live in `static-data/`.

### Data export

Public CSV download at `/data/export.csv` — applies the same `CrimeFilter` params as the data table. Exports human-readable values (person names, city names, weapon names). The data table page includes a "Download CSV" button that passes current filter state to this endpoint. Admin export via `CrimeAdmin` also includes `dehydrate_*` methods for readable victim/perpetrator fields.

### Settings and environment

Settings live in `config/settings.py` and read from a `.env` file. Required env vars: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASS`, `SECRET_KEY`. Optional: `OBJ_STORAGE` (S3-compatible media), social auth keys for ORCID/GitHub/Slack.
