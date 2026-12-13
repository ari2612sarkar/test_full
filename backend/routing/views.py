from __future__ import annotations

from django.conf import settings
from django.utils import timezone
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from routing.serializers import RouteAnalysisRequestSerializer
from routing.services.analysis_service import run_analysis
from routing.services.risk_engine import risk_rules_metadata

API_VERSION = "1.0.0"


class HealthView(APIView):
    """Liveness check. Does not call external providers."""

    def get(self, request: Request) -> Response:
        return Response(
            {
                "status": "ok",
                "service": "weather-aware-truck-routing",
                "version": API_VERSION,
                "time": timezone.now().isoformat(),
                "providers": {
                    "routing": settings.ROUTING_PROVIDER,
                    "geocoding": settings.GEOCODING_PROVIDER,
                    "weather": settings.WEATHER_PROVIDER,
                },
            },
            headers={"Cache-Control": "no-store"},
        )


class RiskRulesView(APIView):
    """The thresholds and load rules the risk engine applies."""

    def get(self, request: Request) -> Response:
        return Response(risk_rules_metadata(), headers={"Cache-Control": "public, max-age=3600"})


class RouteAnalysisView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "route_analysis"

    def post(self, request: Request) -> Response:
        serializer = RouteAnalysisRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = run_analysis(serializer.to_analysis_request())
        return Response(result, headers={"Cache-Control": "no-store"})
