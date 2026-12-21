from django.urls import path
from . import views
app_name = "communications"
urlpatterns = [
    path("communications/", views.announcement_list, name="list"),
    path("communications/new/", views.announcement_create, name="create"),
    path("communications/<uuid:pk>/", views.announcement_detail, name="detail"),
    path("communications/<uuid:pk>/edit/", views.announcement_edit, name="edit"),
    path("communications/<uuid:pk>/publish/", views.announcement_publish, name="publish"),
    path("communications/<uuid:pk>/archive/", views.announcement_archive, name="archive"),
    path("inbox/", views.inbox, name="inbox"),
    path("inbox/<uuid:pk>/read/", views.notification_read, name="read"),
]
