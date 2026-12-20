from django.urls import path

from . import views

app_name = "people"

urlpatterns = [u for r in views.RESOURCES for u in r.urls()] + [
    path("congregants/lookup/", views.congregant_lookup, name="congregant_lookup"),
]
