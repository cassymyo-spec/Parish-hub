from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("parishes/", views.parishes, name="parishes"),
    path("diocese/", views.diocese, name="diocese"),
    path("", views.dashboard, name="dashboard"),
    path("parish/", views.parish_detail, name="parish"),
    path("parish/edit/", views.parish_edit, name="parish_edit"),
    path("parish/outstations/new/", views.outstation_create, name="outstation_create"),
    path("parish/outstations/<uuid:pk>/edit/", views.outstation_edit, name="outstation_edit"),
    path("parish/outstations/<uuid:pk>/delete/", views.outstation_delete, name="outstation_delete"),
    path("settings/", views.settings_page, name="settings"),
    path("settings/email/", views.settings_email_edit, name="settings_email_edit"),
    path("settings/email/test/", views.settings_test_email, name="settings_test_email"),
    path("offline/", views.offline, name="offline"),
    path("sw.js", views.service_worker, name="sw"),
    path("manifest.webmanifest", views.manifest, name="manifest"),
]
