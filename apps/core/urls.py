from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("tickets/new/", views.raise_ticket, name="raise_ticket"),
]
