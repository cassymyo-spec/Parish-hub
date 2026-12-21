"""Read-only financial intelligence built from posted Parish Hub transactions."""
from decimal import Decimal

from django.db.models import Count, DecimalField, F, Q, Sum, Value
from django.db.models.functions import TruncMonth, Coalesce

from finance.models import FinanceAccount, FinanceTransaction

ZERO = Decimal("0.00")
MONEY = DecimalField(max_digits=18, decimal_places=2)


def _money(value):
    return value if value is not None else ZERO


def _balance_at(parish_ids, as_of):
    """Calculate ledger balance from opening balances and posted transactions."""
    if as_of is None:
        return ZERO
    accounts = FinanceAccount.objects.filter(
        guild__isnull=True,
        parish_id__in=parish_ids,
        opening_date__lte=as_of,
    )
    opening = accounts.aggregate(total=Sum("opening_balance"))["total"] or ZERO
    movements = FinanceTransaction.objects.filter(
        account__guild__isnull=True,
        parish_id__in=parish_ids,
        status="posted",
        date__lte=as_of,
        date__gte=F("account__opening_date"),
        account__opening_date__lte=as_of,
    ).aggregate(
        income=Sum("amount", filter=Q(kind="income")),
        expenses=Sum("amount", filter=Q(kind="expense")),
    )
    return opening + _money(movements["income"]) - _money(movements["expenses"])


def _balance_before(parish_ids, day):
    """Opening balance carried into ``day``: accounts open by then, movements before it."""
    accounts = FinanceAccount.objects.filter(
        guild__isnull=True,
        parish_id__in=parish_ids,
        opening_date__lte=day,
    )
    opening = accounts.aggregate(total=Sum("opening_balance"))["total"] or ZERO
    movements = FinanceTransaction.objects.filter(
        account__guild__isnull=True,
        parish_id__in=parish_ids,
        status="posted",
        date__lt=day,
        date__gte=F("account__opening_date"),
        account__opening_date__lte=day,
    ).aggregate(
        income=Sum("amount", filter=Q(kind="income")),
        expenses=Sum("amount", filter=Q(kind="expense")),
    )
    return opening + _money(movements["income"]) - _money(movements["expenses"])


def build_financial_intelligence(parishes, start, end):
    """Return period financial metrics, trends and parish comparisons.

    Only posted transactions are included. Finance records are parish-scoped;
    selecting an outstation cannot narrow transactions because the finance
    transaction model has no outstation relationship.
    """
    parish_ids = parishes.values("pk")
    transactions = FinanceTransaction.objects.filter(
        account__guild__isnull=True,
        parish_id__in=parish_ids,
        status="posted",
        date__range=(start, end),
    )
    totals = transactions.aggregate(
        income=Sum("amount", filter=Q(kind="income")),
        expenditure=Sum("amount", filter=Q(kind="expense")),
        receipts=Count("pk", filter=Q(kind="income")),
        payments=Count("pk", filter=Q(kind="expense")),
    )
    income = _money(totals["income"])
    expenditure = _money(totals["expenditure"])

    giving_rows = list(
        transactions.filter(kind="income", category__system_key__in=("mugove", "chegumi"))
        .values("category__system_key", "category__name")
        .annotate(total=Sum("amount"), transactions=Count("pk"), contributors=Count("congregant_id", distinct=True))
        .order_by("category__system_key")
    )
    giving = {"mugove": ZERO, "chegumi": ZERO, "contributors": transactions.filter(kind="income", category__system_key__in=("mugove", "chegumi")).values("congregant_id").exclude(congregant_id__isnull=True).distinct().count()}
    for row in giving_rows:
        key = row["category__system_key"]
        giving[key] = _money(row["total"])
    giving["total"] = giving["mugove"] + giving["chegumi"]

    monthly = transactions.annotate(month=TruncMonth("date")).values("month").annotate(
        income=Sum("amount", filter=Q(kind="income")),
        expenditure=Sum("amount", filter=Q(kind="expense")),
    ).order_by("month")
    monthly_rows = [{
        "label": row["month"].strftime("%b %Y"),
        "income": _money(row["income"]),
        "expenditure": _money(row["expenditure"]),
        "net": _money(row["income"]) - _money(row["expenditure"]),
    } for row in monthly]

    expense_categories = list(
        transactions.filter(kind="expense")
        .values("category__name")
        .annotate(total=Sum("amount"), transactions=Count("pk"))
        .order_by("-total", "category__name")[:10]
    )
    income_categories = list(
        transactions.filter(kind="income")
        .values("category__name")
        .annotate(total=Sum("amount"), transactions=Count("pk"))
        .order_by("-total", "category__name")[:10]
    )

    opening_balance = _balance_before(parish_ids, start)
    closing_balance = _balance_at(parish_ids, end)

    # Comparisons are grouped by accessible parish. This remains meaningful
    # when the user filters to a deanery/diocese or selects an outstation.
    parish_rows = list(parishes.annotate(
        income=Coalesce(Sum(
            "finance_transactions__amount",
            filter=Q(finance_transactions__account__guild__isnull=True, finance_transactions__status="posted", finance_transactions__kind="income", finance_transactions__date__range=(start, end)),
        ), Value(ZERO), output_field=MONEY),
        expenditure=Coalesce(Sum(
            "finance_transactions__amount",
            filter=Q(finance_transactions__account__guild__isnull=True, finance_transactions__status="posted", finance_transactions__kind="expense", finance_transactions__date__range=(start, end)),
        ), Value(ZERO), output_field=MONEY),
        transaction_count=Count(
            "finance_transactions__pk",
            filter=Q(finance_transactions__account__guild__isnull=True, finance_transactions__status="posted", finance_transactions__date__range=(start, end)),
            distinct=True,
        ),
    ).values("name", "income", "expenditure", "transaction_count").order_by("-income", "name")[:100])
    for row in parish_rows:
        row["net"] = row["income"] - row["expenditure"]

    return {
        "available": True,
        "income": income,
        "expenditure": expenditure,
        "net": income - expenditure,
        "receipts": totals["receipts"] or 0,
        "payments": totals["payments"] or 0,
        "opening_balance": opening_balance,
        "closing_balance": closing_balance,
        "giving": giving,
        "monthly": monthly_rows,
        "expense_categories": expense_categories,
        "income_categories": income_categories,
        "parish_comparisons": parish_rows,
        "comparisons_truncated": len(parish_rows) == 100,
        "outstanding_contributions_available": False,
        "scope_note": "Financial transactions are recorded at parish level; outstation selection does not narrow these totals.",
    }
