from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("start/", views.start, name="start"),
    path("parishes/", views.parishes, name="parishes"),
    path("deaneries/", views.deaneries, name="deaneries"),
    path("deaneries/new/", views.deanery_new, name="deanery_new"),
    path("deaneries/<uuid:pk>/", views.deanery_detail, name="deanery_detail"),
    path("deaneries/<uuid:pk>/change/", views.deanery_change, name="deanery_change"),
    path("parishes/new/", views.parish_new, name="parish_new"),
    path("parishes/<uuid:pk>/", views.parish_manage, name="parish_manage"),
    path("parishes/<uuid:pk>/change/", views.parish_change, name="parish_change"),
    path("parishes/<uuid:pk>/members/new/", views.member_add, name="parish_member_add"),
    path("parishes/members/<uuid:pk>/remove/", views.parishmember_remove, name="parishmember_remove"),
    path("parishes/overseers/", views.overseers, name="overseers"),
    path("parishes/overseers/new/", views.overseer_add, name="overseer_add"),
    path("parishes/overseers/<uuid:pk>/remove/", views.overseer_remove, name="overseer_remove"),
    path("diocese/", views.diocese, name="diocese"),
    path("", views.dashboard, name="dashboard"),
    path("parish/", views.parish_detail, name="parish"),
    path("parish/edit/", views.parish_edit, name="parish_edit"),
    path("parish/outstations/new/", views.outstation_create, name="outstation_create"),
    path("parish/outstations/<uuid:pk>/edit/", views.outstation_edit, name="outstation_edit"),
    path("parish/outstations/<uuid:pk>/delete/", views.outstation_delete, name="outstation_delete"),
    path("settings/", views.settings_page, name="settings"),
    path("settings/email/", views.settings_email_edit, name="settings_email_edit"),
    path("settings/governance/", views.settings_governance_edit, name="settings_governance_edit"),
    path("settings/email/test/", views.settings_test_email, name="settings_test_email"),
    path("offline/", views.offline, name="offline"),
    path("sw.js", views.service_worker, name="sw"),
    path("manifest.webmanifest", views.manifest, name="manifest"),
]
