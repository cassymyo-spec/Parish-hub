from django.urls import path
from . import views
app_name = "guilds"
urlpatterns = [
 path("guilds/", views.guild_list, name="list"),
 path("guilds/new/", views.guild_create, name="create"),
 path("guilds/mine/", views.my_guild_finance, name="mine"),
 path("guilds/<uuid:pk>/", views.guild_detail, name="detail"),
 path("guilds/<uuid:pk>/edit/", views.guild_edit, name="edit"),
 path("guilds/<uuid:pk>/members/add/", views.member_add, name="member_add"),
 path("guild-memberships/<uuid:membership_pk>/transfer/", views.member_transfer, name="transfer"),
 path("guild-memberships/<uuid:membership_pk>/leave/", views.member_leave, name="leave"),
 path("guilds/<uuid:pk>/terms/start/", views.term_create, name="term_create"),
 path("guilds/<uuid:pk>/terms/complete/", views.term_complete, name="term_complete"),
 path("guilds/<uuid:pk>/officers/add/", views.officer_add, name="officer_add"),
 path("guilds/<uuid:pk>/officers/<uuid:officer_pk>/remove/", views.officer_remove, name="officer_remove"),
 path("guilds/<uuid:pk>/accounts/add/", views.account_add, name="account_add"),
 path("guilds/<uuid:pk>/money/add/", views.money_add, name="money_add"),
 path("guilds/<uuid:pk>/transfer/", views.transfer_to_parish, name="transfer_to_parish"),
 path("guilds/<uuid:pk>/money/<uuid:transaction_pk>/void/", views.money_void, name="money_void"),
]
