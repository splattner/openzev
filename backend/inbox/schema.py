from drf_spectacular.openapi import AutoSchema

from .serializers import DeliverContractSerializer


class DocumentSchema(AutoSchema):
    def _get_request_body(self, direction="request"):
        body = super()._get_request_body(direction)
        if self.view.action == "deliver_contract":
            component = self.resolve_serializer(DeliverContractSerializer, direction)
            component.schema["oneOf"] = [{"required": [name]} for name in DeliverContractSerializer.selector_fields]
            # The generator infers body requiredness from top-level required fields.
            body["required"] = True
        return body
