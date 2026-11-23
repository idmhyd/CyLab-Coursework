from django.urls import path

from . import views

app_name = "learning"
urlpatterns = [
    path("challenges/", views.library, name="library"),
    path("paths/<slug:slug>/", views.path_detail, name="path"),
    path("challenges/<slug:slug>/", views.challenge_detail, name="challenge"),
    path("challenges/<slug:slug>/terminal/", views.terminal_command, name="terminal"),
    path("challenges/<slug:slug>/submit/", views.challenge_submit, name="submit"),
]
