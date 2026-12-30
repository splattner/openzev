"""Admin session API (spec §5.8).

``authentication_classes`` is what refuses API keys: the default-deny key
allowlist only covers views in ``accounts``.
"""

from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.authentication import CookieJWTAuthentication
from accounts.permissions import IsAdmin, NotWhileImpersonating

from . import delivery, service
from .serializers import DisclosureConfirmationSerializer, EnableSerializer, StatusSerializer

_SESSION_ONLY = [{"CookieJwtAuth": []}]


def _status_response() -> Response:
    return Response(StatusSerializer(service.current_status()).data)


class InvalidFields(APIException):
    status_code = 400


def _validated(serializer_class, request) -> dict:
    serializer = serializer_class(data=request.data)
    if not serializer.is_valid():
        raise InvalidFields({"code": "validation_error", "detail": "Check the submitted fields."})
    return serializer.validated_data


class _AdminSessionView(APIView):
    authentication_classes = [CookieJWTAuthentication]
    permission_classes = [IsAdmin, NotWhileImpersonating]


class StatusView(_AdminSessionView):
    @extend_schema(auth=_SESSION_ONLY, responses=StatusSerializer)
    def get(self, request):
        return _status_response()


class EnableView(_AdminSessionView):
    @extend_schema(auth=_SESSION_ONLY, request=EnableSerializer, responses=StatusSerializer)
    def post(self, request):
        service.enable(request, **_validated(EnableSerializer, request))
        # So a wrong invitation shows at once. Failures are retried by the task.
        delivery.tick()
        return _status_response()


class ApproveView(_AdminSessionView):
    @extend_schema(auth=_SESSION_ONLY, request=DisclosureConfirmationSerializer, responses=StatusSerializer)
    def post(self, request):
        service.approve(request, **_validated(DisclosureConfirmationSerializer, request))
        return _status_response()


class DisableView(_AdminSessionView):
    @extend_schema(auth=_SESSION_ONLY, request=None, responses=StatusSerializer)
    def post(self, request):
        service.disable(request)
        return _status_response()


class DeleteView(_AdminSessionView):
    @extend_schema(auth=_SESSION_ONLY, request=None, responses=StatusSerializer)
    def post(self, request):
        service.request_deletion(request)
        return _status_response()
