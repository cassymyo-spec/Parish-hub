from django.urls import path
from . import views
app_name = "guilds"
urlpatterns = [
 path("guilds/", views.guild_list, name="list"),
 path("guilds/new/", views.guild_create, name="create"),
 path("guilds/<uuid:pk>/", views.guild_detail, name="detail"),
 path("guilds/<uuid:pk>/edit/", views.guild_edit, name="edit"),
 path("guilds/<uuid:pk>/members/add/", views.member_add, name="member_add"),
 path("guild-memberships/<uuid:membership_pk>/transfer/", views.member_transfer, name="transfer"),
 path("guild-memberships/<uuid:membership_pk>/leave/", views.member_leave, name="leave"),
]
