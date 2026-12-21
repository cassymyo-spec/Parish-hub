# Institutional Intelligence — Phase 4: Financial Intelligence

## Purpose

Phase 4 connects the Institutional Intelligence dashboard to the existing Parish Hub finance ledger. It is a read-only analytics layer: it does not create a second ledger, modify finance transactions, or introduce new finance models.

## Access control and organisational scope

- The Institutional Intelligence page continues to require `reports.view`.
- Financial aggregates are queried only when the current user also has `finance.view` in the selected parish context.
- Parish data is restricted to the already validated `parishes` queryset produced by the overview service, which is derived from `accessible_parishes(user)`.
- Parish comparisons are grouped only over those accessible parishes.
- Users without `finance.view` receive no financial aggregates; the dashboard displays a restricted-access explanation.
- Financial records are parish-level. The current `FinanceTransaction` model has no outstation foreign key, so choosing an outstation does not narrow financial totals. The dashboard states this explicitly.

## Included indicators

### Period totals

- Total income: sum of posted `income` transactions within the selected dates.
- Expenditure: sum of posted `expense` transactions within the selected dates.
- Net movement: income less expenditure.
- Receipt and payment counts: posted income and expense transaction counts.

Draft and void transactions are excluded from every financial intelligence aggregate.

### Ledger balances

Opening balance is the sum of account opening balances for accounts opened by the day before the report start, plus posted account transactions from each account's opening date through that day.

Closing balance applies the same calculation through the report end date. These are ledger-derived balances, not a bank reconciliation statement.

### Recorded giving

The dashboard reports receipts in the existing system categories:

- Mugove — monthly subscriptions.
- Chegumi — tithe.

The distinct contributor count counts unique congregants across both categories, avoiding double-counting a congregant who contributed to both. Only posted income receipts with a linked congregant and one of these system categories contribute to the contributor count.

These metrics describe recorded receipts. They do not represent expected contributions, unpaid pledges, arrears, or debtors.

### Trends and category analysis

- Monthly income and expenditure, grouped by transaction month.
- Expense totals and transaction counts by category.
- Income totals and transaction counts by category.
- Parish-level income, expenditure, net movement and posted transaction count.

Parish comparisons are limited to the first 100 accessible parishes and are ordered by income. The interface indicates when the list is truncated.

## Data limitations

The current finance schema does not include:

- A pledge or expected-contribution schedule.
- A due date or expected amount for Mugove/Chegumi.
- A currency field per account or transaction.
- An outstation relationship on financial transactions.
- Bank statement imports or reconciliation status.

For these reasons, Phase 4 does not calculate outstanding contributions, currency conversions, outstation-level finance, or reconciled bank balances. Amounts are displayed without a currency symbol because the data model does not identify a currency reliably.

## Implementation map

- `institutional_intelligence/services/financial_intelligence.py` — posted-ledger aggregates, balances, giving, monthly trends, categories and parish comparisons.
- `institutional_intelligence/views.py` — finance permission gate and context integration.
- `templates/institutional_intelligence/dashboard.html` — financial intelligence dashboard sections.
- `institutional_intelligence/tests/test_financial_intelligence.py` — period totals, posted-only behavior, parish scoping, giving and empty-period tests.
- `institutional_intelligence/tests/test_overview.py` — finance permission boundary test.

No database migration is required.

## Verification

Run from the project root:

```bash
python manage.py check
python manage.py test institutional_intelligence
```

The finance service should also be exercised against a PostgreSQL test database configured with the project's row-level security migrations. Syntax validation alone does not establish that Django ORM queries or PostgreSQL RLS policies pass in the deployment environment.

## Next steps

1. Add a proper contribution/pledge schedule before reporting outstanding contributions.
2. Add explicit currency support before displaying currency symbols or consolidating mixed currencies.
3. Add bank statement reconciliation before describing balances as reconciled.
4. Consider outstation-level allocation only after the finance domain has a validated allocation model.
