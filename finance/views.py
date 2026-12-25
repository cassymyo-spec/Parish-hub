from datetime import date, timedelta
from decimal import Decimal
import uuid
from django.contrib import messages
from django.db.models import Sum, Q
from django.db.models.functions import TruncMonth
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from accounts.permissions import is_htmx, require
from accounts.services import current_parish, record
from core.models import Parish
from .forms import FinanceAccountForm, FinanceCategoryForm, FinanceTransactionForm
from .models import FinanceAccount, FinanceCategory, FinanceTransaction, ensure_default_categories


def parish_required(request):
    parish = current_parish(request.user)
    return parish


def parse_period(request):
    today = timezone.localdate()
    try:
        start = date.fromisoformat(request.GET.get("start", f"{today.year}-{today.month:02d}-01"))
    except (TypeError, ValueError):
        start = today.replace(day=1)
    try:
        end = date.fromisoformat(request.GET.get("end", today.isoformat()))
    except (TypeError, ValueError):
        end = today
    if end < start:
        start, end = end, start
    return start, end


def transaction_queryset(parish):
    return FinanceTransaction.objects.filter(parish=parish, account__guild__isnull=True).select_related("account", "category", "created_by")


def parse_uuid(value):
    try:
        return uuid.UUID(str(value))
    except (AttributeError, TypeError, ValueError):
        return None


def form_error_payload(form, fallback):
    details = []
    for field_errors in form.errors.get_json_data().values():
        for error in field_errors:
            message = error.get("message")
            if message and message not in details:
                details.append(message)
    message = details[0] if len(details) == 1 else fallback
    return {"error": message, "errors": form.errors.get_json_data()}


def category_error_payload(form):
    return form_error_payload(form, "Please check the category details.")


def account_error_payload(form):
    return form_error_payload(form, "Please check the account details.")


@require("finance.view")
def dashboard(request):
    parish = parish_required(request)
    if not parish:
        return render(request, "finance/empty.html")
    start, end = parse_period(request)
    qs = transaction_queryset(parish).filter(status="posted", date__range=(start, end))
    totals = qs.aggregate(
        income=Sum("amount", filter=Q(kind="income")),
        expenses=Sum("amount", filter=Q(kind="expense")),
    )
    income = totals["income"] or Decimal("0")
    expenses = totals["expenses"] or Decimal("0")
    opening = sum((a.balance_at(start - timedelta(days=1)) for a in parish.finance_accounts.filter(guild__isnull=True)), Decimal("0"))
    closing = opening + income - expenses
    recent = qs[:8]
    categories = FinanceCategory.objects.filter(parish=parish, is_active=True)
    accounts = list(parish.finance_accounts.filter(is_active=True, guild__isnull=True))
    account_rows = [{"account": account, "balance": account.balance_at()} for account in accounts]

    # Analytics are aggregated from posted transactions in the selected period.
    monthly_rows = list(qs.annotate(month=TruncMonth("date")).values("month").annotate(
        income=Sum("amount", filter=Q(kind="income")),
        expenses=Sum("amount", filter=Q(kind="expense")),
    ).order_by("month"))
    month_max = max([max(row["income"] or 0, row["expenses"] or 0) for row in monthly_rows] or [Decimal("1")])
    monthly_analytics = [{
        "label": row["month"].strftime("%b %Y"),
        "income": row["income"] or Decimal("0"),
        "expenses": row["expenses"] or Decimal("0"),
        "income_pct": float((row["income"] or 0) * 100 / month_max),
        "expenses_pct": float((row["expenses"] or 0) * 100 / month_max),
    } for row in monthly_rows]
    expense_rows = list(qs.filter(kind="expense").values("category__name").annotate(total=Sum("amount")).order_by("-total")[:6])
    category_max = max([row["total"] or 0 for row in expense_rows] or [Decimal("1")])
    expense_analytics = [{
        "name": row["category__name"] or "Uncategorised",
        "total": row["total"] or Decimal("0"),
        "pct": float((row["total"] or 0) * 100 / category_max),
    } for row in expense_rows]
    return render(request, "finance/dashboard.html", {
        "start": start, "end": end, "income": income, "expenses": expenses,
        "net": income - expenses, "opening": opening, "closing": closing,
        "recent": recent, "accounts": accounts, "account_rows": account_rows,
        "income_categories": categories.filter(kind="income").count(),
        "expense_categories": categories.filter(kind="expense").count(),
        "monthly_analytics": monthly_analytics, "expense_analytics": expense_analytics,
    })


@require("finance.view")
def cashbook(request):
    parish = parish_required(request)
    if not parish:
        return render(request, "finance/empty.html")
    start, end = parse_period(request)
    account_id = request.GET.get("account", "")
    category_id = request.GET.get("category", "")
    accounts = parish.finance_accounts.filter(is_active=True, guild__isnull=True)
    categories = parish.finance_categories.filter(is_active=True)
    account_uuid, category_uuid = parse_uuid(account_id), parse_uuid(category_id)
    account = accounts.filter(pk=account_uuid).first() if account_uuid else None
    category = categories.filter(pk=category_uuid).first() if category_uuid else None
    rows = transaction_queryset(parish).filter(status="posted", date__range=(start, end))
    if account:
        rows = rows.filter(account=account)
    if category:
        rows = rows.filter(category=category)
        opening = account.balance_at(start - timedelta(days=1))
    else:
        opening = Decimal("0")
        for acc in parish.finance_accounts.filter(guild__isnull=True):
            opening += acc.balance_at(start - timedelta(days=1))
    receipts = rows.filter(kind="income").order_by("date", "created_at")
    payments = rows.filter(kind="expense").order_by("date", "created_at")
    income_total = receipts.aggregate(v=Sum("amount"))["v"] or Decimal("0")
    expense_total = payments.aggregate(v=Sum("amount"))["v"] or Decimal("0")
    closing = opening + income_total - expense_total
    return render(request, "finance/cashbook.html", {
        "start": start, "end": end, "accounts": accounts, "account": account,
        "categories": categories, "category": category, "receipts": receipts, "payments": payments, "opening": opening,
        "income_total": income_total, "expense_total": expense_total, "closing": closing,
    })


@require("finance.view")
def transaction_list(request):
    parish = parish_required(request)
    if not parish:
        return render(request, "finance/empty.html")
    qs = transaction_queryset(parish)
    start, end = parse_period(request)
    qs = qs.filter(date__range=(start, end))
    kind = request.GET.get("kind", "")
    category = request.GET.get("category", "")
    account = request.GET.get("account", "")
    status = request.GET.get("status", "posted")
    search = request.GET.get("q", "").strip()
    all_categories = list(parish.finance_categories.all())
    all_accounts = list(parish.finance_accounts.filter(guild__isnull=True))
    selected_category = next((item for item in all_categories if str(item.pk) == category), None)
    selected_account = next((item for item in all_accounts if str(item.pk) == account), None)
    if kind not in ("income", "expense"):
        kind = ""
    if status not in ("draft", "posted", "void"):
        status = "posted"
    if kind:
        qs = qs.filter(kind=kind)
    if selected_category:
        qs = qs.filter(category=selected_category)
    if selected_account:
        qs = qs.filter(account=selected_account)
    qs = qs.filter(status=status)
    if search:
        qs = qs.filter(Q(description__icontains=search) | Q(reference__icontains=search) | Q(payer_payee__icontains=search))

    totals = qs.aggregate(
        income=Sum("amount", filter=Q(kind="income")),
        expenses=Sum("amount", filter=Q(kind="expense")),
    )
    filter_chips = [f"{start:%d %b %Y} – {end:%d %b %Y}"]
    filter_count = 0
    if kind:
        filter_chips.append("Income only" if kind == "income" else "Expenses only")
        filter_count += 1
    if selected_category:
        filter_chips.append(f"Category: {selected_category.name}")
        filter_count += 1
    if selected_account:
        filter_chips.append(f"Account: {selected_account.name}")
        filter_count += 1
    if status != "posted":
        filter_chips.append(f"Status: {dict((value, label) for value, label in FinanceTransaction.STATUS)[status]}")
        filter_count += 1
    if search:
        filter_count += 1
    return render(request, "finance/transactions.html", {
        "transactions": qs,
        "transaction_count": qs.count(),
        "totals": {"income": totals["income"] or Decimal("0"), "expenses": totals["expenses"] or Decimal("0")},
        "start": start, "end": end, "kind": kind,
        "category": category, "account": account, "status": status, "search": search,
        "selected_category": selected_category, "selected_account": selected_account,
        "filter_chips": filter_chips, "filter_count": filter_count,
        "categories": all_categories, "accounts": all_accounts,
    })


def ensure_defaults(parish):
    if parish.finance_categories.exclude(system_key="").count() < 2:
        ensure_default_categories(parish)


def transaction_initial(request, parish):
    initial = {}
    person = parse_uuid(request.GET.get("congregant"))
    if person:
        initial["congregant"] = person
    key = request.GET.get("category")
    if key:
        category = parish.finance_categories.filter(system_key=key, is_active=True).first()
        if category:
            initial.update(category=category.pk, kind=category.kind)
    return initial


def transaction_form_context(parish, form, title):
    category_value = form["category"].value()
    show_congregant = bool(form["congregant"].errors) or str(category_value or "") in form.fields["category"].widget.congregant_ids
    return {
        "form": form,
        "show_congregant": show_congregant,
        "title": title,
        "today": timezone.localdate(),
        "has_accounts": parish.finance_accounts.filter(is_active=True, guild__isnull=True).exists(),
        "has_categories": parish.finance_categories.filter(is_active=True).exists(),
    }


@require("finance.create")
def transaction_create(request):
    parish = parish_required(request)
    if not parish: return render(request, "finance/empty.html")
    ensure_defaults(parish)
    form = FinanceTransactionForm(request.POST or None, parish=parish, user=request.user, initial=transaction_initial(request, parish))
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.parish, obj.created_by, obj.updated_by = parish, request.user, request.user
        obj.save()
        record(request.user, "created", "Finance transaction", obj.description, parish=parish)
        messages.success(request, "Transaction recorded.")
        return redirect("finance:transactions")
    return render(request, "finance/transaction_form.html", transaction_form_context(parish, form, "Record transaction"))


@require("finance.edit")
def transaction_edit(request, pk):
    parish = parish_required(request)
    obj = get_object_or_404(FinanceTransaction, pk=pk, parish=parish, account__guild__isnull=True)
    if obj.status == "void":
        messages.error(request, "Voided transactions cannot be edited.")
        return redirect("finance:transactions")
    if obj.transfer_ref:
        messages.error(request, "Transfers cannot be edited. Void it and transfer again.")
        return redirect("finance:transactions")
    ensure_defaults(parish)
    form = FinanceTransactionForm(request.POST or None, instance=obj, parish=parish, user=request.user)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.updated_by = request.user
        obj.save()
        record(request.user, "updated", "Finance transaction", obj.description, parish=parish)
        messages.success(request, "Transaction updated.")
        return redirect("finance:transactions")
    return render(request, "finance/transaction_form.html", transaction_form_context(parish, form, "Edit transaction"))


@require("finance.edit")
def transaction_delete(request, pk):
    parish = parish_required(request)
    obj = get_object_or_404(FinanceTransaction, pk=pk, parish=parish, account__guild__isnull=True)
    if request.method == "POST":
        # Financial history is retained: deletion is a void action.
        obj.void(request.user)
        record(request.user, "deleted", "Finance transaction", obj.description, parish=parish)
        messages.success(request, "Transaction voided; its audit history has been retained.")
    return redirect("finance:transactions")


@require("finance.view")
def categories(request):
    parish = parish_required(request)
    if not parish: return render(request, "finance/empty.html")
    ensure_defaults(parish)
    items = list(parish.finance_categories.all())
    return render(request, "finance/categories.html", {
        "categories": items,
        "income_categories": [item for item in items if item.kind == "income"],
        "expense_categories": [item for item in items if item.kind == "expense"],
    })


@require("finance.create")
def category_create(request):
    parish = parish_required(request)
    if not parish: return render(request, "finance/empty.html")
    is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
    is_modal = is_htmx(request) and not is_ajax
    if request.method == "POST":
        data = request.POST.copy()
        if is_ajax and "is_active" not in data:
            data["is_active"] = "on"
        form = FinanceCategoryForm(data, parish=parish)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.parish = parish
            if is_ajax:
                obj.is_active = True
            obj.save()
            if is_ajax:
                return JsonResponse({"id": str(obj.pk), "label": f"{obj.get_kind_display()} · {obj.name}", "kind": obj.kind})
            messages.success(request, "Category created.")
            if is_modal:
                return HttpResponse(status=204, headers={"HX-Redirect": reverse("finance:categories")})
            return redirect(request.POST.get("next") or "finance:categories")
        if is_ajax:
            return JsonResponse(category_error_payload(form), status=400)
    else:
        kind = request.GET.get("kind")
        initial = {"kind": kind} if kind in ("income", "expense") else None
        form = FinanceCategoryForm(parish=parish, initial=initial)
    template = "finance/_category_form_modal.html" if is_modal else "finance/category_form.html"
    return render(request, template, {"form": form, "title": "Add category"})


@require("finance.edit")
def category_edit(request, pk):
    parish = parish_required(request)
    obj = get_object_or_404(FinanceCategory, pk=pk, parish=parish)
    if obj.system_key:
        messages.info(request, f"{obj.short_name} is a default category and cannot be changed.")
        return redirect("finance:categories")
    form = FinanceCategoryForm(request.POST or None, instance=obj, parish=parish)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category updated.")
        return redirect("finance:categories")
    return render(request, "finance/category_form.html", {"form": form, "title": "Edit category"})


@require("finance.view")
def accounts(request):
    parish = parish_required(request)
    if not parish: return render(request, "finance/empty.html")
    rows = [{"account": account, "balance": account.balance_at()} for account in parish.finance_accounts.filter(guild__isnull=True)]
    active_rows = [row for row in rows if row["account"].is_active]
    return render(request, "finance/accounts.html", {
        "accounts": rows,
        "active_count": len(active_rows),
        "inactive_count": len(rows) - len(active_rows),
        "active_total": sum((row["balance"] for row in active_rows), Decimal("0")),
    })


@require("finance.create")
def account_create(request):
    parish = parish_required(request)
    if not parish: return render(request, "finance/empty.html")
    is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
    is_modal = is_htmx(request) and not is_ajax
    if request.method == "POST":
        data = request.POST.copy()
        if is_ajax and "is_active" not in data:
            data["is_active"] = "on"
        form = FinanceAccountForm(data, parish=parish)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.parish = parish
            if is_ajax:
                obj.is_active = True
            obj.save()
            if is_ajax:
                return JsonResponse({"id": str(obj.pk), "label": obj.name, "account_type": obj.account_type})
            messages.success(request, "Cash or bank account created.")
            if is_modal:
                return HttpResponse(status=204, headers={"HX-Redirect": reverse("finance:accounts")})
            return redirect("finance:accounts")
        if is_ajax:
            return JsonResponse(account_error_payload(form), status=400)
    else:
        form = FinanceAccountForm(parish=parish)
    template = "finance/_account_form_modal.html" if is_modal else "finance/account_form.html"
    return render(request, template, {"form": form, "title": "Add finance account"})


@require("finance.edit")
def account_edit(request, pk):
    parish = parish_required(request)
    obj = get_object_or_404(FinanceAccount, pk=pk, parish=parish, guild__isnull=True)
    form = FinanceAccountForm(request.POST or None, instance=obj, parish=parish)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Finance account updated.")
        return redirect("finance:accounts")
    return render(request, "finance/account_form.html", {"form": form, "title": "Edit finance account"})


@require("finance.view")
def reports(request):
    parish = parish_required(request)
    if not parish: return render(request, "finance/empty.html")
    start, end = parse_period(request)
    qs = transaction_queryset(parish).filter(status="posted", date__range=(start, end))
    income = qs.filter(kind="income").aggregate(v=Sum("amount"))["v"] or Decimal("0")
    expense = qs.filter(kind="expense").aggregate(v=Sum("amount"))["v"] or Decimal("0")
    by_category = []
    for category in parish.finance_categories.all():
        total = qs.filter(category=category).aggregate(v=Sum("amount"))["v"] or Decimal("0")
        if total: by_category.append({"category": category, "total": total})
    by_category.sort(key=lambda x: x["total"], reverse=True)
    max_total = max((row["total"] for row in by_category), default=Decimal("0"))
    for row in by_category:
        row["pct"] = float(row["total"] * 100 / max_total) if max_total else 0
    net_value = income - expense
    return render(request, "finance/reports.html", {
        "start": start, "end": end, "income": income, "expenses": expense,
        "net": net_value, "net_abs": abs(net_value), "net_negative": net_value < 0,
        "by_category": by_category,
    })


@require("finance.view")
def report_csv(request):
    parish = parish_required(request)
    start, end = parse_period(request)
    qs = transaction_queryset(parish).filter(status="posted", date__range=(start, end))
    response = HttpResponse("Date,Type,Account,Category,Reference,Description,Payee,Amount\r\n", content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="church-finance-{start}-{end}.csv"'
    for item in qs:
        values = [item.date.isoformat(), item.get_kind_display(), item.account.name, item.category.name, item.reference, item.description, item.payer_payee, str(item.amount)]
        import csv
        from io import StringIO
        buf = StringIO(); csv.writer(buf).writerow(values); response.write(buf.getvalue())
    return response
