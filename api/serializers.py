from django.urls import reverse
from rest_framework import serializers

from locations.models import Location
from mapping_violence.models import Crime, Person, Weapon


def _absolute(request, url):
    if not url:
        return None
    if url.startswith(("http://", "https://")):
        return url
    path = "/" + url.lstrip("/")
    return request.build_absolute_uri(path) if request else path


class PersonStubSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    gender = serializers.SerializerMethodField()

    class Meta:
        model = Person
        fields = ["id", "name", "gender"]

    def get_name(self, obj) -> str:
        return str(obj)

    def get_gender(self, obj) -> str | None:
        return obj.gender or None


class WeaponStubSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="weapon_category")
    subcategory = serializers.CharField(source="weapon_subcategory")

    class Meta:
        model = Weapon
        fields = ["id", "name", "category", "subcategory"]


class LocationInlineSerializer(serializers.ModelSerializer):
    city = serializers.CharField(source="city.name", default=None)
    city_id = serializers.IntegerField(source="city.id", default=None)
    country = serializers.CharField(source="city.country", default=None)
    urban_rural = serializers.SerializerMethodField()
    category = serializers.CharField(source="category_of_space")
    description = serializers.CharField(source="description_of_location")
    latitude = serializers.SerializerMethodField()
    longitude = serializers.SerializerMethodField()
    precision = serializers.SerializerMethodField()

    class Meta:
        model = Location
        fields = [
            "id",
            "name",
            "city",
            "city_id",
            "country",
            "urban_rural",
            "category",
            "sestiere",
            "street",
            "landmark",
            "current_name",
            "description",
            "latitude",
            "longitude",
            "precision",
        ]

    def get_urban_rural(self, obj) -> str:
        return obj.urban_rural or "unknown"

    def get_latitude(self, obj) -> float | None:
        lat = obj.effective_latitude
        return float(lat) if lat is not None else None

    def get_longitude(self, obj) -> float | None:
        lng = obj.effective_longitude
        return float(lng) if lng is not None else None

    def get_precision(self, obj) -> str:
        return "precise" if obj.latitude and obj.longitude else "city"


class WitnessSerializer(serializers.Serializer):
    person = PersonStubSerializer(source="name", allow_null=True)
    claims = serializers.CharField()


class ImageSerializer(serializers.Serializer):
    url = serializers.SerializerMethodField()
    caption = serializers.CharField()
    order = serializers.IntegerField()

    def get_url(self, obj) -> str | None:
        return _absolute(
            self.context.get("request"), obj.image.url if obj.image else ""
        )


class HistoricalDateSerializer(serializers.Serializer):
    edtf = serializers.CharField(source="edtf_date")
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    certainty = serializers.CharField()


class EventStubSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    event_type = serializers.CharField()


class CrimeSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    offense_category_label = serializers.CharField(
        source="get_offense_category_display"
    )
    historical_date = HistoricalDateSerializer(allow_null=True)
    judge = PersonStubSerializer(allow_null=True)
    victims = PersonStubSerializer(source="victim", many=True)
    perpetrators = PersonStubSerializer(source="perpetrator", many=True)
    weapons = WeaponStubSerializer(source="weapon", many=True)
    location = LocationInlineSerializer(source="address", allow_null=True)
    connected_event = EventStubSerializer(allow_null=True)
    witnesses = WitnessSerializer(many=True)
    images = ImageSerializer(many=True)

    class Meta:
        model = Crime
        # Explicit allowlist: staff/workflow fields (assigned_to, input_by,
        # updated_by, import_batch, date_of_entry) must never be public.
        fields = [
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
            "historical_date",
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
            "judge",
            "fatality",
            "violence_caused_death",
            "victims",
            "perpetrators",
            "victim_description",
            "assailant_description",
            "motive",
            "relationship",
            "weapons",
            "location",
            "sestiere",
            "description_of_location",
            "connected_event",
            "source",
            "archival_location",
            "reference",
            "witnesses",
            "images",
        ]

    def get_url(self, obj) -> str:
        return _absolute(
            self.context.get("request"), reverse("crime_detail", args=[obj.id])
        )


class PersonSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    crime_count_as_victim = serializers.IntegerField(read_only=True)
    crime_count_as_perpetrator = serializers.IntegerField(read_only=True)

    class Meta:
        model = Person
        # never notes or external identifiers
        fields = [
            "id",
            "name",
            "first_name",
            "last_name",
            "given_name",
            "honorific",
            "gender",
            "occupation",
            "description",
            "identifying_information",
            "citizenship",
            "nationality_ethnicity",
            "repeat_offender",
            "crime_count_as_victim",
            "crime_count_as_perpetrator",
        ]

    def get_name(self, obj) -> str:
        return str(obj)


class LocationSerializer(LocationInlineSerializer):
    crime_count = serializers.IntegerField(read_only=True)

    class Meta(LocationInlineSerializer.Meta):
        fields = LocationInlineSerializer.Meta.fields + ["crime_count"]


class WeaponSerializer(WeaponStubSerializer):
    class Meta(WeaponStubSerializer.Meta):
        fields = ["id", "name", "definition", "category", "subcategory"]
