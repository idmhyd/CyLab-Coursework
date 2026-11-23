from django.urls import path

from .views import dashboard, leaderboard, overview

app_name = "progress"
urlpatterns = [
    path("", overview, name="overview"),
    path("dashboard/", dashboard, name="dashboard"),
    path("leaderboard/", leaderboard, name="leaderboard"),
]
