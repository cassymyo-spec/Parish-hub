import uuid
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("core", "0001_initial"),
    ]
    operations = [
        migrations.CreateModel(
            name="FinanceAccount",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=100)),
                ("account_type", models.CharField(choices=[("cash", "Cash"), ("bank", "Bank")], default="cash", max_length=8)),
                ("opening_balance", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=14)),
                ("opening_date", models.DateField(default=django.utils.timezone.localdate)),
                ("is_active", models.BooleanField(default=True)),
                ("parish", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="finance_accounts", to="core.parish")),
            ],
            options={"ordering": ["account_type", "name"]},
        ),
        migrations.CreateModel(
            name="FinanceCategory",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=100)),
                ("kind", models.CharField(choices=[("income", "Income"), ("expense", "Expense")], max_length=10)),
                ("is_active", models.BooleanField(default=True)),
                ("parish", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="finance_categories", to="core.parish")),
            ],
            options={"ordering": ["kind", "name"]},
        ),
        migrations.CreateModel(
            name="FinanceTransaction",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("kind", models.CharField(choices=[("income", "Income / Receipt"), ("expense", "Expense / Payment")], max_length=10)),
                ("date", models.DateField(db_index=True, default=django.utils.timezone.localdate)),
                ("reference", models.CharField(blank=True, max_length=60)),
                ("description", models.CharField(max_length=255)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("payer_payee", models.CharField(blank=True, max_length=160)),
                ("notes", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("draft", "Draft"), ("posted", "Posted"), ("void", "Voided")], db_index=True, default="posted", max_length=8)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transactions", to="finance.financeaccount")),
                ("category", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transactions", to="finance.financecategory")),
                ("created_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="finance_entries", to=settings.AUTH_USER_MODEL)),
                ("parish", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="finance_transactions", to="core.parish")),
                ("updated_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="finance_updates", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-date", "-created_at"]},
        ),
        migrations.AddConstraint(model_name="financeaccount", constraint=models.UniqueConstraint(fields=("parish", "name"), name="uniq_finance_account_name")),
        migrations.AddConstraint(model_name="financecategory", constraint=models.UniqueConstraint(fields=("parish", "name", "kind"), name="uniq_finance_category_kind")),
        migrations.AddIndex(model_name="financetransaction", index=models.Index(fields=["parish", "date", "kind"], name="finance_f_parish_1e6f9b_idx")),
        migrations.AddIndex(model_name="financetransaction", index=models.Index(fields=["parish", "status", "date"], name="finance_f_parish_7c1f44_idx")),
    ]
