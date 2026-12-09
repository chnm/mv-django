import csv
import io
import json

from django.core.serializers.json import DjangoJSONEncoder
from rest_framework.renderers import BaseRenderer

SEP = "; "

# Scalar crime fields, in serializer order; nested fields are flattened below.
CRIME_CSV_SCALARS = [
    "id",
    "number",
    "url",
    "status",
    "crime",
    "offense_category",
    "offense_category_label",
    "description_of_case",
    "date",
    "year",
    "month",
    "day",
    "day_of_week",
    "time",
    "time_of_day",
    "liturgical_occasion",
    "court",
    "court_classification",
    "trial_phase",
    "arbitration",
    "sentence",
    "sentence_in_absentia",
    "sentence_enforced",
    "pardoned",
    "convicted",
    "accord",
    "accord_date",
    "fatality",
    "violence_caused_death",
    "victim_description",
    "assailant_description",
    "motive",
    "relationship",
    "sestiere",
    "description_of_location",
    "source",
    "archival_location",
    "reference",
]

CRIME_CSV_COLUMNS = CRIME_CSV_SCALARS + [
    "victim_names",
    "victim_ids",
    "victim_genders",
    "perpetrator_names",
    "perpetrator_ids",
    "perpetrator_genders",
    "weapon_names",
    "weapon_ids",
    "weapon_categories",
    "location_id",
    "location_name",
    "city",
    "city_id",
    "country",
    "latitude",
    "longitude",
    "precision",
    "urban_rural",
    "judge_id",
    "judge_name",
    "event_id",
    "event_name",
    "edtf",
    "date_start",
    "date_end",
    "date_certainty",
    "witness_names",
    "witness_ids",
    "image_urls",
]


def _join(items, key):
    return SEP.join("" if i.get(key) is None else str(i[key]) for i in items)


def flatten_crime(record: dict) -> dict:
    """One CrimeSerializer record -> one CSV row (nested lists joined with '; ')."""
    row = {k: record.get(k) for k in CRIME_CSV_SCALARS}
    for role in ("victim", "perpetrator"):
        people = record[f"{role}s"]
        row[f"{role}_names"] = _join(people, "name")
        row[f"{role}_ids"] = _join(people, "id")
        row[f"{role}_genders"] = _join(people, "gender")
    weapons = record["weapons"]
    row["weapon_names"] = _join(weapons, "name")
    row["weapon_ids"] = _join(weapons, "id")
    row["weapon_categories"] = _join(weapons, "category")
    loc = record["location"] or {}
    row.update(
        location_id=loc.get("id"),
        location_name=loc.get("name"),
        city=loc.get("city"),
        city_id=loc.get("city_id"),
        country=loc.get("country"),
        latitude=loc.get("latitude"),
        longitude=loc.get("longitude"),
        precision=loc.get("precision"),
        urban_rural=loc.get("urban_rural"),
    )
    judge = record["judge"] or {}
    row.update(judge_id=judge.get("id"), judge_name=judge.get("name"))
    event = record["connected_event"] or {}
    row.update(event_id=event.get("id"), event_name=event.get("name"))
    hd = record["historical_date"] or {}
    row.update(
        edtf=hd.get("edtf"),
        date_start=hd.get("start_date"),
        date_end=hd.get("end_date"),
        date_certainty=hd.get("certainty"),
    )
    witnesses = [w["person"] for w in record["witnesses"] if w["person"]]
    row["witness_names"] = _join(witnesses, "name")
    row["witness_ids"] = _join(witnesses, "id")
    row["image_urls"] = _join(record["images"], "url")
    return row


def write_csv(rows, columns):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: "" if v is None else v for k, v in row.items()})
    return buf.getvalue().encode("utf-8")


class CrimeCSVRenderer(BaseRenderer):
    media_type = "text/csv"
    format = "csv"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = (renderer_context or {}).get("response")
        if isinstance(data, dict) and "id" in data:  # detail endpoint: one row
            data = [data]
        if not isinstance(data, list):  # errors (404, throttled, bad params)
            return write_csv([data], list(data)) if isinstance(data, dict) else b""
        if response is not None:
            response["Content-Disposition"] = (
                'attachment; filename="mapping-violence-crimes.csv"'
            )
        return write_csv((flatten_crime(r) for r in data), CRIME_CSV_COLUMNS)


class CrimeGeoJSONRenderer(BaseRenderer):
    media_type = "application/geo+json"
    format = "geojson"
    charset = None  # JSON is UTF-8 by definition; keeps Content-Type exact

    def render(self, data, accepted_media_type=None, renderer_context=None):
        if isinstance(data, dict) and "id" in data:  # detail endpoint
            data = [data]
        if not isinstance(data, list):  # errors (404, throttled, bad params)
            return json.dumps(data).encode()
        features, skipped = [], 0
        for record in data:
            loc = dict(record["location"] or {})
            lat, lng = loc.pop("latitude", None), loc.pop("longitude", None)
            if lat is None or lng is None:
                skipped += 1
                continue
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [lng, lat]},
                    "properties": {**record, "location": loc},
                }
            )
        collection = {
            "type": "FeatureCollection",
            "skipped_no_coordinates": skipped,
            "features": features,
        }
        return json.dumps(collection, cls=DjangoJSONEncoder).encode()


class AggregateCSVRenderer(BaseRenderer):
    media_type = "text/csv"
    format = "csv"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        if not isinstance(data, list):
            return write_csv([data], list(data)) if isinstance(data, dict) else b""
        columns = list(data[0]) if data else ["count"]
        return write_csv(data, columns)
