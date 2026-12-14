from django.urls import include, path

urlpatterns = [
    path("api/v1/", include("routing.urls")),
]

# Unknown URLs and errors outside DRF views still answer with the JSON error envelope.
handler404 = "routing.exceptions.json_not_found"
handler500 = "routing.exceptions.json_server_error"
