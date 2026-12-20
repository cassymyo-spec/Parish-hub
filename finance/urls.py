from django.urls import path
from . import views

app_name = "finance"
urlpatterns = [
    path("finance/", views.dashboard, name="dashboard"),
    path("finance/accounts/", views.accounts, name="accounts"),
    path("finance/accounts/new/", views.account_create, name="account_create"),
    path("finance/accounts/<uuid:pk>/edit/", views.account_edit, name="account_edit"),
    path("finance/cashbook/", views.cashbook, name="cashbook"),
    path("finance/transactions/", views.transaction_list, name="transactions"),
    path("finance/transactions/new/", views.transaction_create, name="transaction_create"),
    path("finance/transactions/<uuid:pk>/edit/", views.transaction_edit, name="transaction_edit"),
    path("finance/transactions/<uuid:pk>/delete/", views.transaction_delete, name="transaction_delete"),
    path("finance/categories/", views.categories, name="categories"),
    path("finance/categories/new/", views.category_create, name="category_create"),
    path("finance/categories/<uuid:pk>/edit/", views.category_edit, name="category_edit"),
    path("finance/reports/", views.reports, name="reports"),
    path("finance/reports/export.csv", views.report_csv, name="report_csv"),
]
