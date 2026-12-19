from django.contrib import admin
from .models import FinanceAccount, FinanceCategory, FinanceTransaction

@admin.register(FinanceAccount)
class FinanceAccountAdmin(admin.ModelAdmin):
    list_display = ("name", "parish", "account_type", "opening_balance", "opening_date", "is_active")
    list_filter = ("parish", "account_type", "is_active")
    search_fields = ("name", "parish__name")

@admin.register(FinanceCategory)
class FinanceCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parish", "kind", "is_active")
    list_filter = ("parish", "kind", "is_active")
    search_fields = ("name", "parish__name")

@admin.register(FinanceTransaction)
class FinanceTransactionAdmin(admin.ModelAdmin):
    list_display = ("date", "parish", "kind", "description", "category", "account", "amount", "status")
    list_filter = ("parish", "kind", "status", "account", "category", "date")
    search_fields = ("description", "reference", "payer_payee")
    date_hierarchy = "date"
