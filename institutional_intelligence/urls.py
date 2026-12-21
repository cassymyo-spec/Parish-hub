from django.urls import path
from . import views

app_name = "institutional_intelligence"
urlpatterns = [
    path("intelligence/", views.dashboard, name="dashboard"),
]
