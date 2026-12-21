from django.contrib import admin

from .models import Deanery, Outstation, Parish


class OutstationInline(admin.TabularInline):
    model = Outstation
    extra = 0


@admin.register(Parish)
class ParishAdmin(admin.ModelAdmin):
    list_display = ("name", "deanery", "diocese", "is_active")
    list_filter = ("deanery__diocese", "deanery", "is_active")
    search_fields = ("name", "deanery__name", "diocese__name")
    readonly_fields = ("diocese",)
    inlines = [OutstationInline]


@admin.register(Deanery)
class DeaneryAdmin(admin.ModelAdmin):
    list_display = ("name", "diocese", "is_active")
    list_filter = ("diocese", "is_active")
    search_fields = ("name", "diocese__name")
