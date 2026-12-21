from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("", include("people.urls")),
    path("", include("sacraments.urls")),
    path("", include("finance.urls")),
    path("", include("guilds.urls")),
    path("", include("governance.urls")),
    path("", include("meetings.urls")),
    path("", include("records.urls")),
    path("", include("communications.urls")),
    path("", include("institutional_intelligence.urls")),
    path("", include("core.urls")),
]

handler403 = "core.views.permission_denied"
