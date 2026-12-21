from django.urls import path
from . import views
app_name = "governance"
urlpatterns = [
    path("leadership/", views.committee_list, name="list"),
    path("leadership/new/", views.committee_create, name="create"),
    path("leadership/<uuid:pk>/edit/", views.committee_edit, name="edit"),
    path("leadership/<uuid:pk>/complete/", views.committee_complete, name="complete"),
    path("leadership/<uuid:pk>/appointments/new/", views.appointment_create, name="appointment_create"),
    path("leadership/appointments/<uuid:pk>/delete/", views.appointment_delete, name="appointment_delete"),
]
