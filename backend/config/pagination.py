from drf_spectacular.settings import spectacular_settings
from rest_framework.pagination import PageNumberPagination


class ContractPageNumberPagination(PageNumberPagination):
    def get_paginated_response_schema(self, schema):
        page = super().get_paginated_response_schema(schema)
        # DRF always sends both links, with null at the corresponding end of the list.
        page["required"].extend(["next", "previous"])
        # DRF emits OpenAPI 3.0 nullability even in newer schemas.
        if not spectacular_settings.OAS_VERSION.startswith("3.0"):
            for name in ("next", "previous"):
                link = page["properties"][name]
                link.pop("nullable", None)
                link["type"] = ["string", "null"]
        return page
