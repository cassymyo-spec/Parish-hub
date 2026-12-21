from django.urls import path
from . import views
app_name = "meetings"
urlpatterns = [
    path("meetings/", views.meeting_list, name="list"),
    path("meetings/new/", views.meeting_create, name="create"),
    path("meetings/<uuid:pk>/", views.meeting_detail, name="detail"),
    path("meetings/<uuid:pk>/edit/", views.meeting_edit, name="edit"),
    path("meetings/<uuid:pk>/agenda/add/", views.agenda_add, name="agenda_add"),
    path("meetings/<uuid:pk>/attendance/add/", views.attendance_add, name="attendance_add"),
    path("meetings/<uuid:pk>/minutes/", views.minutes_save, name="minutes_save"),
    path("meetings/<uuid:pk>/resolutions/add/", views.resolution_add, name="resolution_add"),
    path("meetings/<uuid:pk>/actions/add/", views.action_add, name="action_add"),
    path("meetings/<uuid:pk>/status/<str:status>/", views.meeting_status, name="status"),
    path("meetings/actions/<uuid:pk>/status/<str:status>/", views.action_status, name="action_status"),
]
