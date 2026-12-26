from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import FeatureFlag
from accounts.permissions import HasZevAccess
from zev.models import Zev

from .calculator import FeasibilityInput, ParticipantInput, compute_feasibility
from .prefill import build_prefill
from .serializers import (
    FeasibilityInputSerializer,
    FeasibilityPrefillSerializer,
    FeasibilityResultSerializer,
)


def _feasibility_disabled_response() -> Response:
    """Both calculator endpoints enforce the feature flag even for direct API calls."""
    return Response(
        {"detail": "The feasibility calculator is currently disabled."},
        status=status.HTTP_403_FORBIDDEN,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def feasibility_calculator_enabled(request):
    """Expose the calculator flag to all signed-in users for navigation.

    is_enabled falls back to the code default, so a page load needs no writes.
    """
    return Response({"enabled": FeatureFlag.is_enabled(FeatureFlag.FEASIBILITY_CALCULATOR_ENABLED)})


class FeasibilityCalculateView(APIView):
    """Stateless vZEV feasibility calculation.

    Not scoped to a specific ZEV — any authenticated user can run planning
    scenarios (e.g. a prospect evaluating whether to form a vZEV at all).
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        if not FeatureFlag.is_enabled(FeatureFlag.FEASIBILITY_CALCULATOR_ENABLED):
            return _feasibility_disabled_response()

        input_serializer = FeasibilityInputSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)

        validated = dict(input_serializer.validated_data)
        validated["participants"] = tuple(
            ParticipantInput(**participant) for participant in validated["participants"]
        )

        inputs = FeasibilityInput(**validated)
        result = compute_feasibility(inputs)

        return Response(FeasibilityResultSerializer(result).data)


class FeasibilityPrefillView(APIView):
    """Prefill the calculator from a ZEV the caller can view.

    This requires community read access because it exposes participant names and tariffs.
    """

    permission_classes = [IsAuthenticated, HasZevAccess]

    def get(self, request, zev_id, *args, **kwargs):
        if not FeatureFlag.is_enabled(FeatureFlag.FEASIBILITY_CALCULATOR_ENABLED):
            return _feasibility_disabled_response()

        zev = self._get_accessible_zev(zev_id)
        if zev is None:
            return Response({"detail": "ZEV not found or not accessible."}, status=status.HTTP_404_NOT_FOUND)

        prefill = build_prefill(zev)
        return Response(FeasibilityPrefillSerializer(prefill).data)

    def _get_accessible_zev(self, zev_id):
        from zev.access import can_view

        zev = Zev.objects.filter(id=zev_id).first()
        return zev if zev is not None and can_view(self.request.user, zev) else None
