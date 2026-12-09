from django.core.cache import caches
from django.test import TestCase
from django.urls import reverse


class SchemaDocsTestCase(TestCase):
    def test_schema_endpoint_returns_openapi(self):
        response = self.client.get(reverse("api-schema"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"openapi: 3", response.content)

    def test_docs_page_renders(self):
        response = self.client.get(reverse("api-docs"))
        self.assertEqual(response.status_code, 200)


from decimal import Decimal

from locations.models import City, Location
from mapping_violence.filters import CrimeFilter
from mapping_violence.models import (
    Crime,
    CrimeImage,
    Person,
    Weapon,
    Witness,
)

FORBIDDEN_KEYS = {
    "assigned_to",
    "input_by",
    "updated_by",
    "import_batch",
    "date_of_entry",
    "status_logs",
    "notes",
}


def make_crime(**overrides):
    """City → Location → Crime with 2 victims, 1 perpetrator, 2 weapons,
    1 witness and 1 image."""
    city, _ = City.objects.get_or_create(
        name="Bologna",
        defaults={
            "country": "Italy",
            "latitude": Decimal("44.4949"),
            "longitude": Decimal("11.3426"),
        },
    )
    location, _ = Location.objects.get_or_create(
        name="Piazza Maggiore",
        city=city,
        defaults={
            "latitude": Decimal("44.4938"),
            "longitude": Decimal("11.3430"),
            "urban_rural": "urban",
        },
    )
    fields = {
        "number": "B-1",
        "crime": "stabbing",
        "year": "1580",
        "status": "done",
        "address": location,
    }
    fields.update(overrides)
    crime = Crime.objects.create(**fields)
    v1 = Person.objects.create(first_name="Anna", last_name="Falier", gender="F")
    v2 = Person.objects.create(first_name="Marco", last_name="Bon", gender="M")
    p1 = Person.objects.create(first_name="Zuane", last_name="Moro", gender="M")
    crime.victim.add(v1, v2)
    crime.perpetrator.add(p1)
    w1 = Weapon.objects.create(name="Sword", weapon_category="blade")
    w2 = Weapon.objects.create(name="Pistol", weapon_category="firearm")
    crime.weapon.add(w1, w2)
    Witness.objects.create(name=v1, crime=crime, claims="saw it", notes="secret")
    # a stored file name is enough for .url; avoids writing to MEDIA_ROOT
    CrimeImage.objects.create(
        crime=crime, image="crime_images/x.gif", caption="folio 1"
    )
    return crime


def walk_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from walk_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk_keys(v)


class CrimeEndpointTestCase(TestCase):
    url = "/api/v1/crimes/"

    def test_list_returns_paginated_results(self):
        make_crime()
        data = self.client.get(self.url).json()
        self.assertEqual(set(data), {"count", "next", "previous", "results"})

    def test_record_shape(self):
        make_crime()
        rec = self.client.get(self.url).json()["results"][0]
        self.assertEqual(len(rec["victims"]), 2)
        self.assertEqual(set(rec["victims"][0]), {"id", "name", "gender"})
        self.assertEqual(
            set(rec["weapons"][0]), {"id", "name", "category", "subcategory"}
        )
        self.assertEqual(rec["location"]["precision"], "precise")
        self.assertEqual(rec["status"], "done")
        self.assertEqual(rec["witnesses"][0]["claims"], "saw it")
        self.assertEqual(rec["images"][0]["caption"], "folio 1")

    def test_detail(self):
        crime = make_crime()
        rec = self.client.get(f"{self.url}{crime.id}/").json()
        self.assertEqual(rec["id"], crime.id)

    def test_forbidden_fields_absent(self):
        make_crime()
        rec = self.client.get(self.url).json()["results"][0]
        self.assertFalse(FORBIDDEN_KEYS & set(walk_keys(rec)))

    def test_city_fallback_coordinates(self):
        city = City.objects.create(
            name="Modena", latitude=Decimal("44.6471"), longitude=Decimal("10.9250")
        )
        loc = Location.objects.create(name="Somewhere", city=city)
        Crime.objects.create(address=loc)
        loc_json = self.client.get(self.url).json()["results"][0]["location"]
        self.assertEqual(loc_json["latitude"], 44.6471)
        self.assertEqual(loc_json["longitude"], 10.925)
        self.assertEqual(loc_json["precision"], "city")

    def test_null_location(self):
        Crime.objects.create()
        rec = self.client.get(self.url).json()["results"][0]
        self.assertIsNone(rec["location"])

    def test_blank_person(self):
        crime = Crime.objects.create()
        crime.victim.add(Person.objects.create())
        victim = self.client.get(self.url).json()["results"][0]["victims"][0]
        self.assertEqual(victim["name"], "")
        self.assertIsNone(victim["gender"])

    def test_page_size_all(self):
        for i in range(3):
            Crime.objects.create(number=str(i))
        data = self.client.get(self.url, {"page_size": "all"}).json()
        self.assertIsInstance(data, list)
        self.assertEqual(len(data), 3)

    def test_page_size_invalid_and_clamped(self):
        Crime.objects.create()
        self.assertEqual(
            self.client.get(self.url, {"page_size": "abc"}).status_code, 200
        )
        self.assertEqual(
            self.client.get(self.url, {"page_size": "99999"}).status_code, 200
        )

    def test_query_count_constant(self):
        make_crime()
        # count, crimes (+FKs), victims, perpetrators, weapons, witnesses,
        # witness persons, images: constant regardless of result size
        with self.assertNumQueries(8):
            self.client.get(self.url)
        for i in range(4):
            make_crime(number=f"N{i}")
        caches["api"].clear()  # the list is cached for 5 minutes
        with self.assertNumQueries(8):
            self.client.get(self.url)

    def test_filters_match_crimefilter(self):
        make_crime(status="done")
        make_crime(status="triage", number="B-2")
        for params in ({"status": "done"}, {"weapon_category": "blade"}):
            api_ids = {
                r["id"] for r in self.client.get(self.url, params).json()["results"]
            }
            expected = set(
                CrimeFilter(params, Crime.objects.all()).qs.values_list("id", flat=True)
            )
            self.assertEqual(api_ids, expected)


class CrimeCSVTestCase(TestCase):
    url = "/api/v1/crimes/"

    def _rows(self, params):
        import csv
        import io

        response = self.client.get(self.url, {"format": "csv", **params})
        self.assertEqual(response.status_code, 200)
        self.assertIn("mapping-violence-crimes.csv", response["Content-Disposition"])
        return list(csv.reader(io.StringIO(response.content.decode())))

    def test_csv_header_order(self):
        from api.renderers import CRIME_CSV_COLUMNS

        make_crime()
        self.assertEqual(self._rows({})[0], CRIME_CSV_COLUMNS)

    def test_csv_joins(self):
        make_crime(offense_category="homicide")
        header, row = self._rows({})
        rec = dict(zip(header, row, strict=True))
        self.assertEqual(rec["victim_names"], "Marco Bon; Anna Falier")
        self.assertEqual(rec["weapon_categories"], "firearm; blade")
        self.assertEqual(rec["offense_category"], "homicide")
        self.assertEqual(rec["witness_names"], "Anna Falier")
        self.assertNotIn("claims", header)

    def test_csv_unpaginated(self):
        for i in range(3):
            Crime.objects.create(number=str(i))
        self.assertEqual(len(self._rows({"page_size": "1"})) - 1, 3)

    def test_csv_respects_filters(self):
        make_crime(status="done")
        make_crime(status="triage", number="B-2")
        header, *rows = self._rows({"status": "done"})
        status_col = header.index("status")
        self.assertEqual([r[status_col] for r in rows], ["done"])

    def test_csv_null_location(self):
        Crime.objects.create()
        header, row = self._rows({})
        rec = dict(zip(header, row, strict=True))
        self.assertEqual(rec["location_id"], "")
        self.assertEqual(rec["latitude"], "")


class CrimeGeoJSONTestCase(TestCase):
    url = "/api/v1/crimes/"

    def _get(self, params=None):
        response = self.client.get(self.url, {"format": "geojson", **(params or {})})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/geo+json")
        import json

        return json.loads(response.content)

    def test_geojson_feature_per_crime(self):
        make_crime()
        make_crime(number="B-2")
        data = self._get({"page_size": "1"})
        self.assertEqual(data["type"], "FeatureCollection")
        self.assertEqual(len(data["features"]), 2)
        coords = {tuple(f["geometry"]["coordinates"]) for f in data["features"]}
        self.assertEqual(len(coords), 1)

    def test_geojson_skips_no_coords(self):
        Crime.objects.create()
        city = City.objects.create(name="Nowhere")
        Crime.objects.create(address=Location.objects.create(name="X", city=city))
        data = self._get()
        self.assertEqual(data["skipped_no_coordinates"], 2)
        self.assertEqual(data["features"], [])

    def test_geojson_coordinate_order(self):
        make_crime()
        feature = self._get()["features"][0]
        self.assertEqual(feature["geometry"]["coordinates"], [11.343, 44.4938])
        self.assertNotIn("latitude", feature["properties"]["location"])
        self.assertEqual(feature["properties"]["number"], "B-1")


class AggregateTestCase(TestCase):
    url = "/api/v1/crimes/aggregate/"

    def _get(self, params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_group_by_year(self):
        Crime.objects.create(year="1580")
        Crime.objects.create(year="1580")
        Crime.objects.create(year="1590")
        self.assertEqual(
            self._get({"group_by": "year"}),
            [{"year": "1580", "count": 2}, {"year": "1590", "count": 1}],
        )

    def test_group_by_disallowed(self):
        self.assertEqual(
            self.client.get(self.url, {"group_by": "notes"}).status_code, 400
        )
        self.assertEqual(self.client.get(self.url).status_code, 400)

    def test_decade_messy_years(self):
        for year in ("1583", "158?", ""):
            Crime.objects.create(year=year)
        self.assertEqual(
            self._get({"group_by": "decade"}),
            [{"decade": "1580", "count": 1}, {"decade": None, "count": 2}],
        )

    def test_m2m_counts_once_per_value(self):
        sword = Weapon.objects.create(name="Sword", weapon_category="blade")
        dagger = Weapon.objects.create(name="Dagger", weapon_category="blade")
        gun = Weapon.objects.create(name="Gun", weapon_category="firearm")
        Crime.objects.create().weapon.add(sword, dagger)
        Crime.objects.create().weapon.add(sword, gun)
        self.assertEqual(
            self._get({"group_by": "weapon_category"}),
            [
                {"weapon_category": "blade", "count": 2},
                {"weapon_category": "firearm", "count": 1},
            ],
        )

    def test_gender_null_group(self):
        Crime.objects.create().victim.add(Person.objects.create(last_name="X"))
        self.assertEqual(
            self._get({"group_by": "victim_gender"}),
            [{"victim_gender": None, "count": 1}],
        )

    def test_filters_apply(self):
        Crime.objects.create(status="done")
        Crime.objects.create(status="triage")
        self.assertEqual(
            self._get({"group_by": "status", "status": "done"}),
            [{"status": "done", "count": 1}],
        )

    def test_two_dimensions(self):
        Crime.objects.create(year="1580", fatality=True)
        Crime.objects.create(year="1580", fatality=False)
        self.assertEqual(len(self._get({"group_by": "year, fatality"})), 2)

    def test_aggregate_csv(self):
        Crime.objects.create(year="1580")
        response = self.client.get(self.url, {"group_by": "year", "format": "csv"})
        self.assertEqual(
            response.content.decode().splitlines(), ["year,count", "1580,1"]
        )


class ReferenceEndpointTestCase(TestCase):
    def test_persons_list_and_counts(self):
        anna = Person.objects.create(first_name="Anna", last_name="Falier")
        for _ in range(2):
            Crime.objects.create().victim.add(anna)
        rec = self.client.get("/api/v1/persons/").json()["results"][0]
        self.assertEqual(rec["crime_count_as_victim"], 2)
        self.assertEqual(rec["crime_count_as_perpetrator"], 0)
        self.assertEqual(rec["name"], "Anna Falier")

    def test_persons_no_notes(self):
        Person.objects.create(last_name="X", notes="private")
        rec = self.client.get("/api/v1/persons/").json()["results"][0]
        self.assertFalse(FORBIDDEN_KEYS & set(rec))

    def test_persons_q(self):
        Person.objects.create(last_name="Falier")
        Person.objects.create(last_name="Bon")
        results = self.client.get("/api/v1/persons/", {"q": "fal"}).json()["results"]
        self.assertEqual([r["last_name"] for r in results], ["Falier"])

    def test_locations_crime_count_and_precision(self):
        make_crime()
        make_crime(number="B-2")
        rec = self.client.get("/api/v1/locations/").json()["results"][0]
        self.assertEqual(rec["crime_count"], 2)
        self.assertEqual(rec["precision"], "precise")
        self.assertNotIn("notes", rec)

    def test_weapons_shape(self):
        Weapon.objects.create(name="Sword", weapon_category="blade", definition="d")
        rec = self.client.get("/api/v1/weapons/").json()["results"][0]
        self.assertEqual(
            set(rec), {"id", "name", "definition", "category", "subcategory"}
        )


class SchemaQualityTestCase(TestCase):
    def test_schema_validates(self):
        import tempfile

        from django.core.management import call_command

        with tempfile.NamedTemporaryFile(suffix=".yaml") as f:
            call_command(
                "spectacular", "--validate", "--fail-on-warn", "--file", f.name
            )

    def test_schema_lists_filters(self):
        schema = self.client.get(reverse("api-schema"), {"format": "json"}).json()
        params = {
            p["name"] for p in schema["paths"]["/api/v1/crimes/"]["get"]["parameters"]
        }
        self.assertTrue({"status", "offense_category", "page_size"} <= params)
        agg = schema["paths"]["/api/v1/crimes/aggregate/"]["get"]["parameters"]
        self.assertIn("group_by", {p["name"] for p in agg})

    def test_description_has_license_placeholder(self):
        content = self.client.get(reverse("api-schema")).content
        self.assertIn(b"Data license: to be determined", content)


class ReviewFixesTestCase(TestCase):
    def test_api_cache_is_separate_and_bounded(self):
        from django.conf import settings

        api_cache = settings.CACHES["api"]
        self.assertLessEqual(api_cache["OPTIONS"]["MAX_ENTRIES"], 50)
        self.assertNotIn("MAX_ENTRIES", settings.CACHES["default"].get("OPTIONS", {}))

    def test_throttle_ignores_spoofed_forwarded_for(self):
        statuses = [
            self.client.get(
                "/api/v1/weapons/", HTTP_X_FORWARDED_FOR=f"10.0.0.{i}"
            ).status_code
            for i in range(61)
        ]
        self.assertEqual(statuses[-1], 429)

    def test_detail_csv_is_one_row(self):
        crime = make_crime()
        response = self.client.get(f"/api/v1/crimes/{crime.id}/", {"format": "csv"})
        lines = response.content.decode().splitlines()
        from api.renderers import CRIME_CSV_COLUMNS

        self.assertEqual(lines[0].split(","), CRIME_CSV_COLUMNS)
        self.assertEqual(len(lines), 2)

    def test_detail_geojson_is_feature_collection(self):
        import json

        crime = make_crime()
        response = self.client.get(f"/api/v1/crimes/{crime.id}/", {"format": "geojson"})
        data = json.loads(response.content)
        self.assertEqual(data["type"], "FeatureCollection")
        self.assertEqual(data["features"][0]["properties"]["id"], crime.id)


class NoAuthTestCase(TestCase):
    def test_schema_has_no_security_schemes(self):
        schema = self.client.get(reverse("api-schema"), {"format": "json"}).json()
        self.assertNotIn("securitySchemes", schema.get("components", {}))
        # [{}] is OpenAPI for "no authentication required"
        security = schema["paths"]["/api/v1/crimes/"]["get"].get("security", [{}])
        self.assertEqual(security, [{}])


class BulkThrottleTestCase(TestCase):
    def test_bulk_requests_have_their_own_lower_limit(self):
        from unittest import mock

        from api.throttles import BulkRateThrottle

        with mock.patch.object(BulkRateThrottle, "rate", "2/hour", create=True):
            url = "/api/v1/crimes/"
            self.assertEqual(self.client.get(url, {"format": "csv"}).status_code, 200)
            self.assertEqual(
                self.client.get(url, {"page_size": "all"}).status_code, 200
            )
            self.assertEqual(
                self.client.get(url, {"format": "geojson"}).status_code, 429
            )
            # ordinary paginated JSON is not counted against the bulk limit
            self.assertEqual(self.client.get(url).status_code, 200)


class AgentFilesTestCase(TestCase):
    def test_robots_txt(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/plain"))
        body = response.content.decode()
        for line in ("Disallow: /data/?", "Disallow: /map/?", "Disallow: /admin/"):
            self.assertIn(line, body)
        self.assertIn("Allow: /api/v1/docs/", body)

    def test_llms_txt(self):
        response = self.client.get("/llms.txt")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/markdown"))
        body = response.content.decode()
        self.assertTrue(body.startswith("# Mapping Violence"))
        self.assertIn("http://testserver/api/v1/docs/", body)
        self.assertIn("http://testserver/api/v1/schema/", body)


class ConditionalGetTestCase(TestCase):
    def test_repeat_request_gets_304(self):
        Weapon.objects.create(name="Sword")
        first = self.client.get("/api/v1/weapons/")
        self.assertIn("ETag", first)
        again = self.client.get("/api/v1/weapons/", HTTP_IF_NONE_MATCH=first["ETag"])
        self.assertEqual(again.status_code, 304)
