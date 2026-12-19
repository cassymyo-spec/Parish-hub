from datetime import date, timedelta
from decimal import Decimal
from django.contrib import messages
from django.db import transaction
from django.db.models import Sum, Q
from django.db.models.functions import TruncMonth
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from accounts.permissions import require
from accounts.services import current_parish, record
from core.models import Parish
from .forms import FinanceAccountForm, FinanceCategoryForm, FinanceTransactionForm
from .models import FinanceAccount, FinanceCategory, FinanceTransaction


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
    return FinanceTransaction.objects.filter(parish=parish).select_related("account", "category", "created_by")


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
    opening = sum((a.balance_at(start - timedelta(days=1)) for a in parish.finance_accounts.all()), Decimal("0"))
    closing = opening + income - expenses
    recent = qs[:8]
    categories = FinanceCategory.objects.filter(parish=parish, is_active=True)
    accounts = parish.finance_accounts.filter(is_active=True)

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
        "net": income-expenses, "opening": opening, "closing": closing,
        "recent": recent, "accounts": accounts, "income_categories": categories.filter(kind="income").count(),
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
    accounts = parish.finance_accounts.filter(is_active=True)
    categories = parish.finance_categories.filter(is_active=True)
    account = accounts.filter(pk=account_id).first() if account_id else None
    category = categories.filter(pk=category_id).first() if category_id else None
    rows = transaction_queryset(parish).filter(status="posted", date__range=(start, end))
    if account:
        rows = rows.filter(account=account)
    if category:
        rows = rows.filter(category=category)
        opening = account.balance_at(start - timedelta(days=1))
    else:
        opening = Decimal("0")
        for acc in parish.finance_accounts.all():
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
    if kind in ("income", "expense"): qs = qs.filter(kind=kind)
    if category: qs = qs.filter(category_id=category)
    if account: qs = qs.filter(account_id=account)
    if status in ("draft", "posted", "void"): qs = qs.filter(status=status)
    if search: qs = qs.filter(Q(description__icontains=search) | Q(reference__icontains=search) | Q(payer_payee__icontains=search))
    return render(request, "finance/transactions.html", {
        "transactions": qs, "start": start, "end": end, "kind": kind,
        "category": category, "account": account, "status": status, "search": search,
        "categories": parish.finance_categories.filter(is_active=True),
        "accounts": parish.finance_accounts.filter(is_active=True),
    })


@require("finance.create")
def transaction_create(request):
    parish = parish_required(request)
    if not parish: return render(request, "finance/empty.html")
    form = FinanceTransactionForm(request.POST or None, parish=parish)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.parish, obj.created_by, obj.updated_by = parish, request.user, request.user
        obj.save()
        record(request.user, "created", "Finance transaction", obj.description, parish=parish)
        messages.success(request, "Transaction recorded.")
        return redirect("finance:transactions")
    return render(request, "finance/transaction_form.html", {"form": form, "title": "Record transaction"})


@require("finance.edit")
def transaction_edit(request, pk):
    parish = parish_required(request)
    obj = get_object_or_404(FinanceTransaction, pk=pk, parish=parish)
    if obj.status == "void":
        messages.error(request, "Voided transactions cannot be edited.")
        return redirect("finance:transactions")
    form = FinanceTransactionForm(request.POST or None, instance=obj, parish=parish)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.updated_by = request.user
        obj.save()
        record(request.user, "updated", "Finance transaction", obj.description, parish=parish)
        messages.success(request, "Transaction updated.")
        return redirect("finance:transactions")
    return render(request, "finance/transaction_form.html", {"form": form, "title": "Edit transaction"})


@require("finance.edit")
def transaction_delete(request, pk):
    parish = parish_required(request)
    obj = get_object_or_404(FinanceTransaction, pk=pk, parish=parish)
    if request.method == "POST":
        # Financial history is retained: deletion is a void action.
        obj.status = "void"
        obj.updated_by = request.user
        obj.save()
        record(request.user, "deleted", "Finance transaction", obj.description, parish=parish)
        messages.success(request, "Transaction voided; its audit history has been retained.")
    return redirect("finance:transactions")


@require("finance.view")
def categories(request):
    parish = parish_required(request)
    if not parish: return render(request, "finance/empty.html")
    items = parish.finance_categories.all()
    return render(request, "finance/categories.html", {"categories": items})


@require("finance.create")
def category_create(request):
    parish = parish_required(request)
    if not parish: return render(request, "finance/empty.html")
    form = FinanceCategoryForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            obj = form.save(commit=False); obj.parish = parish
            obj.save()
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse({"id": str(obj.pk), "label": f"{obj.get_kind_display()} · {obj.name}", "kind": obj.kind})
            messages.success(request, "Category created.")
            return redirect(request.POST.get("next") or "finance:categories")
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"error": "Please check the category details.", "errors": form.errors.get_json_data()}, status=400)
    return render(request, "finance/category_form.html", {"form": form, "title": "Create category"})


@require("finance.edit")
def category_edit(request, pk):
    parish = parish_required(request)
    obj = get_object_or_404(FinanceCategory, pk=pk, parish=parish)
    form = FinanceCategoryForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, "Category updated.")
        return redirect("finance:categories")
    return render(request, "finance/category_form.html", {"form": form, "title": "Edit category"})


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
    return render(request, "finance/reports.html", {
        "start": start, "end": end, "income": income, "expenses": expense,
        "net": income-expense, "by_category": by_category,
    })


@require("finance.view")
def report_csv(request):
    parish = parish_required(request)
    start, end = parse_period(request)
    qs = transaction_queryset(parish).filter(status="posted", date__range=(start, end))
    response = HttpResponse("Date,Type,Account,Category,Reference,Description,Payee,Amount\\n", content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="church-finance-{start}-{end}.csv"'
    for item in qs:
        values = [item.date.isoformat(), item.get_kind_display(), item.account.name, item.category.name, item.reference, item.description, item.payer_payee, str(item.amount)]
        import csv
        from io import StringIO
        buf = StringIO(); csv.writer(buf).writerow(values); response.write(buf.getvalue())
    return response


@require("finance.create")
def account_create(request):
    parish = parish_required(request)
    if not parish: return render(request, "finance/empty.html")
    form = FinanceAccountForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False); obj.parish = parish; obj.save()
        messages.success(request, "Cash or bank account created.")
        return redirect("finance:dashboard")
    return render(request, "finance/account_form.html", {"form": form, "title": "Add finance account"})
