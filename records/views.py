from core.modal import modal_form
import mimetypes
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from access_control.policies import accessible_parishes, has_permission, permission_codes_for
from accounts.permissions import forbidden, require
from accounts.services import record
from core.models import Parish
from core.crud import location_q
from .forms import DocumentForm, DocumentVersionForm
from .models import Document, DocumentVersion


def document_scope_filter(user):
    if user.is_superuser:
        return Q()
    parishes = accessible_parishes(user)
    allowed_ids = [p.pk for p in parishes if "records.view" in permission_codes_for(user, p)]
    allowed = Parish.objects.filter(pk__in=allowed_ids)
    station_filter = location_q(user, "outstation")
    station_scope = Q(scope_type=Document.OUTSTATION, outstation__parish__in=allowed)
    if station_filter is not None:
        station_scope &= station_filter
    return (Q(scope_type=Document.PARISH, parish__in=allowed)
            | Q(scope_type=Document.OUTSTATION, outstation__parish__in=allowed) & station_scope
            | Q(scope_type=Document.DEANERY, deanery_id__in=allowed.values("deanery_id"))
            | Q(scope_type=Document.DIOCESE, diocese_id__in=allowed.values("diocese_id")))


def can_manage_document(user, document):
    if user.is_superuser:
        return True
    if not has_permission(user, "records.create") and not has_permission(user, "records.edit"):
        return False
    parish = getattr(user, "parish", None)
    if not parish:
        return False
    if document.scope_type == Document.PARISH:
        restricted = bool(user.outstation_ids or user.main_church_access) and not user.is_parish_admin
        return document.parish_id == parish.pk and (user.is_parish_admin or user.main_church_access or not restricted)
    if document.scope_type == Document.OUTSTATION:
        restricted = bool(user.outstation_ids or user.main_church_access) and not user.is_parish_admin
        return document.outstation.parish_id == parish.pk and (not restricted or document.outstation_id in user.outstation_ids)
    return False


def _document(request, pk):
    return get_object_or_404(Document.objects.filter(document_scope_filter(request.user)).select_related("diocese", "deanery", "parish", "outstation", "created_by"), pk=pk)

@login_required
@require("records.view")
def document_list(request):
    documents = Document.objects.filter(document_scope_filter(request.user)).select_related("diocese", "deanery", "parish", "outstation")
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    status = request.GET.get("status", "")
    if query:
        documents = documents.filter(Q(title__icontains=query) | Q(reference_number__icontains=query) | Q(description__icontains=query))
    if category:
        documents = documents.filter(category=category)
    if status:
        documents = documents.filter(status=status)
    return render(request, "records/list.html", {"documents": documents, "query": query, "category": category, "status": status, "categories": Document.CATEGORIES, "statuses": Document.STATUS_CHOICES, "can_create": has_permission(request.user, "records.create")})

@login_required
@require("records.create")
@modal_form
def document_create(request):
    form = DocumentForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        document = form.save(commit=False)
        document.created_by = request.user
        if not request.user.is_superuser and not can_manage_document(request.user, document):
            return forbidden(request)
        document.save()
        record(request.user, "created", "Official document", document.title, parish=document.parish_context)
        messages.success(request, "Document record created. Upload its first file version next.")
        return redirect("records:detail", pk=document.pk)
    return render(request, "records/form.html", {"form": form, "title": "Add official document"})

@login_required
@require("records.view")
def document_detail(request, pk):
    document = _document(request, pk)
    can_manage = can_manage_document(request.user, document)
    return render(request, "records/detail.html", {"document": document, "can_manage": can_manage, "version_form": DocumentVersionForm()})

@login_required
@require("records.create")
def version_upload(request, pk):
    document = _document(request, pk)
    if request.method != "POST" or not can_manage_document(request.user, document):
        return forbidden(request)
    form = DocumentVersionForm(request.POST, request.FILES)
    if form.is_valid():
        version = form.save(commit=False)
        version.document = document
        version.uploaded_by = request.user
        version.version_number = (document.versions.order_by("-version_number").values_list("version_number", flat=True).first() or 0) + 1
        version.save()
        record(request.user, "uploaded", "Document version", f"{document.title} v{version.version_number}", parish=document.parish_context)
        messages.success(request, f"Version {version.version_number} uploaded.")
    else:
        messages.error(request, "Please select a valid file no larger than 20 MB.")
    return redirect("records:detail", pk=document.pk)

@login_required
@require("records.view")
def version_download(request, pk):
    version = get_object_or_404(DocumentVersion.objects.select_related("document"), pk=pk)
    document = _document(request, version.document_id)
    if not version.file:
        raise Http404
    path = Path(version.file.path)
    if not path.is_file():
        raise Http404
    filename = Path(version.original_filename or path.name).name.replace('"', "")
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return FileResponse(version.file.open("rb"), as_attachment=True, filename=filename, content_type=content_type)

@login_required
@require("records.edit")
@require_POST
def document_publish(request, pk):
    document = _document(request, pk)
    if not can_manage_document(request.user, document):
        return forbidden(request)
    if not document.versions.exists():
        messages.error(request, "Upload at least one file version before publishing this document.")
        return redirect("records:detail", pk=document.pk)
    document.status = Document.PUBLISHED
    document.save(update_fields=["status", "updated_at"])
    record(request.user, "published", "Official document", document.title, parish=document.parish_context)
    messages.success(request, "Document published.")
    return redirect("records:detail", pk=document.pk)

@login_required
@require("records.edit")
@require_POST
def document_archive(request, pk):
    document = _document(request, pk)
    if not can_manage_document(request.user, document):
        return forbidden(request)
    document.status = Document.ARCHIVED
    document.save(update_fields=["status", "updated_at"])
    record(request.user, "archived", "Official document", document.title, parish=document.parish_context)
    messages.success(request, "Document archived. Its versions remain available as historical records.")
    return redirect("records:detail", pk=document.pk)
