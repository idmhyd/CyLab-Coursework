from django.urls import path

from . import views

app_name = "vulnerabilities"
urlpatterns = [
    path("", views.explorer, name="explorer"),
    path("<str:cve_id>/", views.vulnerability_detail, name="detail"),
]
