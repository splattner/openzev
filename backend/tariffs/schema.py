"""OpenAPI constraints that DRF's tariff fields cannot express on their own."""

from drf_spectacular.extensions import OpenApiSerializerExtension
from drf_spectacular.plumbing import build_choice_field
from drf_spectacular.settings import spectacular_settings
from rest_framework import serializers

from .models import SourceComponent
from .serializers import (
    TARIFF_CATEGORIES,
    TariffPeriodSerializer,
    TariffSerializer,
    VseTariffImportApplyRequestSerializer,
    VseTariffPeriodPreviewSerializer,
)


# Map the matched serializer instance so subclasses retain their own fields.
# The default extension implementation maps the registered base class.
class TariffPeriodSchema(OpenApiSerializerExtension):
    target_class = TariffPeriodSerializer
    match_subclasses = True

    def map_serializer(self, auto_schema, direction):
        schema = auto_schema._map_serializer(self.target, direction, bypass_extensions=True)
        # The live schema shares components across reads and writes. Only the
        # split snapshot can require every output field without changing POST.
        if direction == "response" and spectacular_settings.COMPONENT_SPLIT_REQUEST:
            schema["required"] = list(schema["properties"])
        # Tariff windows use local clock times, without the offset required by RFC 3339.
        for name in ("time_from", "time_to"):
            field = schema["properties"][name]
            field.pop("format", None)
            field["pattern"] = r"^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d{1,6})?)?$"
        return schema


class VseTariffPeriodPreviewSchema(TariffPeriodSchema):
    target_class = VseTariffPeriodPreviewSerializer


class TariffSchema(OpenApiSerializerExtension):
    target_class = TariffSerializer
    match_subclasses = True

    def map_serializer(self, auto_schema, direction):
        schema = auto_schema._map_serializer(self.target, direction, bypass_extensions=True)
        properties = schema["properties"]
        # The shared model choices also include the invoice-only charge category.
        properties["category"].update(build_choice_field(serializers.ChoiceField(choices=TARIFF_CATEGORIES)))
        if direction == "response" and spectacular_settings.COMPONENT_SPLIT_REQUEST:
            properties["source_component"].update(build_choice_field(
                serializers.ChoiceField(choices=SourceComponent.choices, allow_blank=True),
            ))
            schema["required"] = list(properties)
        if "initial_periods" in properties:
            properties["initial_periods"]["minItems"] = 1
        elif direction == "request":
            schema["not"] = {"anyOf": [{"required": ["initial_periods"]}, {"required": ["initial_percentage"]}]}
        return schema


class VseTariffImportApplyRequestSchema(OpenApiSerializerExtension):
    target_class = VseTariffImportApplyRequestSerializer

    def map_serializer(self, auto_schema, direction):
        schema = super().map_serializer(auto_schema, direction)
        # drf-spectacular omits allow_empty=False on a nested ListSerializer.
        schema["properties"]["selections"]["minItems"] = 1
        return schema
