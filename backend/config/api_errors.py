"""Coded API errors and DRF retry delays."""
from rest_framework import serializers
from rest_framework.exceptions import Throttled
from rest_framework.views import exception_handler


class ApiErrorSerializer(serializers.Serializer):
    """API error with a code and fallback message."""

    code = serializers.CharField()
    detail = serializers.CharField()
    params = serializers.DictField(required=False)


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None and isinstance(exc, Throttled) and isinstance(exc.detail, str):
        response.data["code"] = "throttled"
        # DRF rounds the wait up to whole seconds for Retry-After.
        if exc.wait is not None and exc.wait > 0:
            response.data["params"] = {"wait_seconds": exc.wait}
    return response
