from django.urls import path
from . import views

app_name = "records"
urlpatterns = [
    path("documents/", views.document_list, name="list"),
    path("documents/new/", views.document_create, name="create"),
    path("documents/<uuid:pk>/", views.document_detail, name="detail"),
    path("documents/<uuid:pk>/versions/", views.version_upload, name="version_upload"),
    path("documents/versions/<uuid:pk>/download/", views.version_download, name="version_download"),
    path("documents/<uuid:pk>/publish/", views.document_publish, name="publish"),
    path("documents/<uuid:pk>/archive/", views.document_archive, name="archive"),
]
