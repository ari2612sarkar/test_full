from django.urls import path

from routing.views import HealthView, RiskRulesView, RouteAnalysisView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("risk-rules/", RiskRulesView.as_view(), name="risk-rules"),
    path("routes/analyze/", RouteAnalysisView.as_view(), name="route-analysis"),
]
