from django.contrib import admin
from .models import Document, DocumentVersion

class DocumentVersionInline(admin.TabularInline):
    model = DocumentVersion
    extra = 0
    readonly_fields = ("version_number", "original_filename", "file_size", "uploaded_by", "created_at")

@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "reference_number", "category", "scope_type", "status", "updated_at")
    list_filter = ("category", "scope_type", "status")
    search_fields = ("title", "reference_number", "description")
    inlines = (DocumentVersionInline,)

@admin.register(DocumentVersion)
class DocumentVersionAdmin(admin.ModelAdmin):
    list_display = ("document", "version_number", "original_filename", "file_size", "uploaded_by", "created_at")
    readonly_fields = ("document", "version_number", "file", "original_filename", "content_type", "file_size", "change_summary", "uploaded_by", "created_at")
