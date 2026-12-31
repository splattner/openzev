from drf_spectacular.extensions import OpenApiSerializerExtension
from drf_spectacular.openapi import AutoSchema

from .serializers import DeliverContractSerializer, UploadDocumentSerializer, UploadErrorSerializer


class UploadErrorSchema(OpenApiSerializerExtension):
    target_class = UploadErrorSerializer

    def map_serializer(self, auto_schema, direction):
        # DRF reports individual invalid UUIDs by list index. A PDF rejection
        # must match the coded shape, never the ordinary field-error branch.
        rejection = super().map_serializer(auto_schema, direction)
        messages = {"type": "array", "items": {"type": "string"}}
        fields = dict.fromkeys(UploadDocumentSerializer().fields, messages)
        fields["participant_ids"] = {"oneOf": [messages, {"type": "object", "additionalProperties": messages}]}
        fields["detail"] = {"type": "string"}
        return {"oneOf": [rejection, {
            "type": "object", "minProperties": 1, "additionalProperties": False, "properties": fields,
        }]}


class DocumentSchema(AutoSchema):
    def _get_request_body(self, direction="request"):
        body = super()._get_request_body(direction)
        if self.view.action == "deliver_contract":
            component = self.resolve_serializer(DeliverContractSerializer, direction)
            component.schema["oneOf"] = [{"required": [name]} for name in DeliverContractSerializer.selector_fields]
            # The generator infers body requiredness from top-level required fields.
            body["required"] = True
        return body
