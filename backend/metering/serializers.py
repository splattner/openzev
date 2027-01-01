from rest_framework import serializers
from .models import MeterReading, ImportLog, QuarantinedReading
from .deletion import protection_code


class MeterReadingSerializer(serializers.ModelSerializer):
    class Meta:
        model = MeterReading
        exclude = ["estimate_ref"]
        read_only_fields = tuple(field.name for field in MeterReading._meta.fields)


class QuarantinedReadingSerializer(serializers.ModelSerializer):
    """Held observations with provenance and the accepted value, if any."""

    meter_id = serializers.CharField(source="metering_point.meter_id", read_only=True)
    accepted_energy_kwh = serializers.DecimalField(
        max_digits=12, decimal_places=4, read_only=True, allow_null=True
    )

    class Meta:
        model = QuarantinedReading
        fields = (
            "id",
            "metering_point",
            "meter_id",
            "timestamp",
            "direction",
            "energy_kwh",
            "resolution",
            "condition",
            "business_reason",
            "import_source",
            "import_batch",
            "source_document_id",
            "source_delivery_id",
            "source_creation",
            "source_product",
            "source_unit",
            "source_meter_id",
            "created_at",
            "accepted_energy_kwh",
        )
        read_only_fields = fields


class ImportLogListSerializer(serializers.ModelSerializer):
    zev_name = serializers.CharField(source="zev.name", read_only=True, allow_null=True)
    imported_by_display = serializers.SerializerMethodField()
    deletable = serializers.SerializerMethodField()
    deletion_protection_code = serializers.SerializerMethodField()

    class Meta:
        model = ImportLog
        exclude = ["reading_changes", "csv_decision"]
        read_only_fields = tuple(field.name for field in ImportLog._meta.fields)

    def get_imported_by_display(self, obj):
        user = obj.imported_by
        if user is None:
            return None
        return user.get_full_name() or user.username or user.email or None

    def get_deletable(self, obj):
        return protection_code(obj) is None

    def get_deletion_protection_code(self, obj):
        return protection_code(obj)


class ImportLogSerializer(ImportLogListSerializer):
    class Meta(ImportLogListSerializer.Meta):
        exclude = None
        fields = "__all__"


class ImportUUIDField(serializers.UUIDField):
    def to_internal_value(self, data):
        # DRF also accepts JSON integers as UUIDs. The review contract uses strings.
        if not isinstance(data, str):
            self.fail("invalid", value=data)
        return super().to_internal_value(data)


class ReviewedImportSerializer(serializers.Serializer):
    id = ImportUUIDField()
    batch_id = ImportUUIDField()


class BulkDeleteImportsSerializer(serializers.Serializer):
    # Older servers ignore extra fields, but reject both of these modes before deleting.
    mode = serializers.ChoiceField(choices=["reviewed_all", "reviewed_period"])
    zev_id = ImportUUIDField(required=False, allow_null=True)
    date_from = serializers.DateField(required=False, allow_null=True)
    date_to = serializers.DateField(required=False, allow_null=True)
    reviewed_imports = ReviewedImportSerializer(many=True)

    def to_internal_value(self, data):
        if isinstance(data, dict):
            data = data.copy()
            if data.get("zev_id") == "":
                data.pop("zev_id")
            if data.get("mode") == "reviewed_all":
                data.pop("date_from", None)
                data.pop("date_to", None)
        return super().to_internal_value(data)

    def validate_reviewed_imports(self, value):
        reviewed = {entry["id"]: entry["batch_id"] for entry in value}
        if len(reviewed) != len(value):
            raise serializers.ValidationError("Each import may only appear once.")
        return reviewed
