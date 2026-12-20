from django.urls import path

from . import views

app_name = "sacraments"

urlpatterns = [u for r in views.RESOURCES for u in r.urls()] + [
    path("certificates/<str:kind>/<uuid:pk>/", views.certificate, name="certificate"),
    path("certificates/<str:kind>/<uuid:pk>/file/", views.certificate_file, name="certificate_file"),
]
