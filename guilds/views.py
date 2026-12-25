from django.contrib import messages
from django.db import transaction
import uuid
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.contrib.auth.decorators import login_required
from accounts.permissions import forbidden, require
from accounts.services import current_parish, record
from people.models import Congregant
from core.modal import modal_form
from django.views.decorators.http import require_POST
from access_control.policies import has_permission
from finance.models import FinanceAccount, FinanceCategory, FinanceTransaction
from governance.models import GovernanceSettings
from .models import Guild, GuildMembership, GuildOfficer, GuildTerm
from .forms import AddMemberForm, GuildAccountForm, GuildForm, GuildMoneyForm, GuildTransferForm, OfficerForm, TermForm, TransferForm


def money_allowed(user, guild, op):
    """Parish finance staff, or a treasurer of this particular guild."""
    if has_permission(user, f"finance.{op}"):
        return True
    return has_permission(user, f"guild_finance.{op}") and guild.treasurers.filter(pk=user.pk).exists()


@login_required
def my_guild_finance(request):
    parish = current_parish(request.user)
    guilds = list(request.user.treasurer_of.filter(parish=parish)) if parish else []
    if not has_permission(request.user, "guild_finance.view"):
        return forbidden(request)
    if len(guilds) == 1:
        return redirect("guilds:detail", pk=guilds[0].pk)
    return render(request, "guilds/mine.html", {"guilds": guilds})


def parish_or_none(user):
    return current_parish(user)

@require("guilds.view")
def guild_list(request):
    parish = parish_or_none(request.user)
    if not parish:
        return render(request, "guilds/empty.html")
    qs = Guild.objects.filter(parish=parish).annotate(active_members=Count("memberships", filter=Q(memberships__status="active")))
    q = request.GET.get("q", "").strip()
    age = request.GET.get("age", "")
    if q: qs = qs.filter(Q(name__icontains=q) | Q(leader__icontains=q))
    if age: qs = qs.filter(age_group=age)
    return render(request, "guilds/list.html", {"guilds": qs, "q": q, "age": age, "age_groups": Guild.AGE_GROUPS})

@modal_form
@require("guilds.create")
def guild_create(request):
    parish = parish_or_none(request.user)
    form = GuildForm(request.POST or None, user=request.user, parish=parish)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False); obj.parish = parish; obj.save(); form.save_m2m()
        record(request.user, "created", "Guild", obj.name, parish=parish)
        messages.success(request, "Guild created.")
        return redirect("guilds:detail", pk=obj.pk)
    return render(request, "partials/page_form.html", {"form": form, "title": "Create guild", "submit_label": "Save guild"})

@modal_form
@require("guilds.edit")
def guild_edit(request, pk):
    parish = parish_or_none(request.user); obj = get_object_or_404(Guild, parish=parish, pk=pk)
    form = GuildForm(request.POST or None, instance=obj, user=request.user, parish=parish)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, "Guild updated."); return redirect("guilds:detail", pk=obj.pk)
    return render(request, "partials/page_form.html", {"form": form, "title": "Edit guild", "submit_label": "Save guild", "guild": obj})

@login_required
def guild_detail(request, pk):
    parish = parish_or_none(request.user); guild = get_object_or_404(Guild, parish=parish, pk=pk)
    if not has_permission(request.user, "guilds.view") and not money_allowed(request.user, guild, "view"):
        return forbidden(request)
    memberships = guild.memberships.filter(status="active").select_related("congregant").order_by("congregant__last_name", "congregant__first_name")
    history = guild.memberships.exclude(status="active").select_related("congregant").order_by("-ended_on")[:30]
    term = guild.terms.filter(status="active").first()
    officers = list(term.officers.select_related("congregant")) if term else []
    context = {"guild": guild, "memberships": memberships, "history": history, "term": term, "officers": officers,
               "chair": next((o.congregant.full_name for o in officers if o.position == "chairman"), guild.leader),
               "past_terms": guild.terms.filter(status="completed").prefetch_related("officers__congregant")}
    if money_allowed(request.user, guild, "view"):
        context.update(can_record=money_allowed(request.user, guild, "create"),
                       can_void=money_allowed(request.user, guild, "edit"),
                       parish_finance=has_permission(request.user, "finance.edit"))
        accounts = list(guild.accounts.all())
        posted = FinanceTransaction.objects.filter(parish=parish, account__guild=guild, status="posted")
        context.update(
            show_finance=True, accounts=accounts, balance=sum((a.balance_at() for a in accounts), 0),
            money=posted.aggregate(income=Sum("amount", filter=Q(kind="income")), expense=Sum("amount", filter=Q(kind="expense"))),
            transactions=posted.select_related("account")[:10])
    return render(request, "guilds/detail.html", context)

@modal_form
@require("guilds.create")
def member_add(request, pk):
    parish = parish_or_none(request.user); guild = get_object_or_404(Guild, parish=parish, pk=pk)
    form = AddMemberForm(request.POST or None, user=request.user, parish=parish, guild=guild)
    if request.method == "POST" and form.is_valid():
        member = form.cleaned_data["congregant"]
        if GuildMembership.objects.filter(parish=parish, congregant=member, status="active").exists():
            form.add_error("congregant", "This congregant already belongs to an active guild.")
        else:
            GuildMembership.objects.create(parish=parish, guild=guild, congregant=member, joined_on=form.cleaned_data["joined_on"], notes=form.cleaned_data["notes"], changed_by=request.user)
            record(request.user, "created", "Guild membership", member.full_name, f"Joined {guild.name}", parish=parish)
            messages.success(request, f"{member.full_name} added to {guild.name}.")
            return redirect("guilds:detail", pk=guild.pk)
    return render(request, "partials/page_form.html", {"form": form, "guild": guild, "title": "Add member", "subtitle": guild.name, "submit_label": "Add to guild"})

@modal_form
@require("guilds.edit")
def member_transfer(request, membership_pk):
    parish = parish_or_none(request.user)
    membership = get_object_or_404(GuildMembership.objects.select_related("guild", "congregant"), parish=parish, pk=membership_pk, status="active")
    form = TransferForm(request.POST or None, user=request.user, parish=parish, current_guild=membership.guild)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            target = form.cleaned_data["to_guild"]
            date = form.cleaned_data["transfer_date"]
            membership.status = GuildMembership.TRANSFERRED; membership.ended_on = date; membership.save()
            GuildMembership.objects.create(parish=parish, congregant=membership.congregant, guild=target, joined_on=date, notes=form.cleaned_data["notes"], changed_by=request.user)
            record(request.user, "updated", "Guild membership", membership.congregant.full_name, f"{membership.guild.name} → {target.name}", parish=parish)
        messages.success(request, f"{membership.congregant.full_name} transferred to {target.name}.")
        return redirect("guilds:detail", pk=target.pk)
    return render(request, "partials/page_form.html", {"form": form, "guild": membership.guild, "title": "Transfer member", "subtitle": membership.congregant.full_name, "submit_label": "Transfer", "membership": membership})

@require("guilds.edit")
def member_leave(request, membership_pk):
    parish = parish_or_none(request.user)
    membership = get_object_or_404(GuildMembership, parish=parish, pk=membership_pk, status="active")
    if request.method == "POST":
        membership.status = GuildMembership.LEFT; membership.ended_on = timezone.localdate(); membership.save()
        messages.success(request, "Guild membership ended. The congregant record remains unchanged.")
    return redirect("guilds:detail", pk=membership.guild_id)


def _guild(request, pk):
    parish = current_parish(request.user)
    return parish, get_object_or_404(Guild, parish=parish, pk=pk)


def _form_page(request, form, title, guild, label):
    return render(request, "partials/page_form.html", {"form": form, "title": title, "subtitle": guild.name, "submit_label": label})


@modal_form
@require("guilds.edit")
def term_create(request, pk):
    parish, guild = _guild(request, pk)
    if guild.terms.filter(status="active").exists():
        messages.error(request, "Complete the current term first.")
        return redirect("guilds:detail", pk=guild.pk)
    form = TermForm(request.POST or None, parish=parish)
    if request.method == "POST" and form.is_valid():
        start = form.cleaned_data["term_start"]
        years = GovernanceSettings.load().tenure_years
        try:
            end = start.replace(year=start.year + years)
        except ValueError:
            end = start.replace(year=start.year + years, day=28)
        GuildTerm.objects.create(parish=parish, guild=guild, term_start=start, term_end=end)
        record(request.user, "created", "Guild term", guild.name, parish=parish)
        messages.success(request, "Leadership term started.")
        return redirect("guilds:detail", pk=guild.pk)
    return _form_page(request, form, "Start leadership term", guild, "Start term")


@require("guilds.edit")
@require_POST
def term_complete(request, pk):
    parish, guild = _guild(request, pk)
    guild.terms.filter(status="active").update(status="completed", completed_on=timezone.localdate())
    record(request.user, "updated", "Guild term", guild.name, "Term completed", parish=parish)
    return redirect("guilds:detail", pk=guild.pk)


@modal_form
@require("guilds.edit")
def officer_add(request, pk):
    parish, guild = _guild(request, pk)
    term = get_object_or_404(GuildTerm, guild=guild, status="active")
    form = OfficerForm(request.POST or None, parish=parish, term=term)
    if request.method == "POST" and form.is_valid():
        GuildOfficer.objects.create(parish=parish, term=term, **form.cleaned_data)
        record(request.user, "created", "Guild officer", form.cleaned_data["congregant"].full_name, guild.name, parish=parish)
        messages.success(request, "Officer added.")
        return redirect("guilds:detail", pk=guild.pk)
    return _form_page(request, form, "Add officer", guild, "Add officer")


@require("guilds.edit")
@require_POST
def officer_remove(request, pk, officer_pk):
    parish, guild = _guild(request, pk)
    officer = get_object_or_404(GuildOfficer, pk=officer_pk, parish=parish, term__guild=guild, term__status="active")
    officer.delete()
    record(request.user, "deleted", "Guild officer", guild.name, parish=parish)
    return redirect("guilds:detail", pk=guild.pk)


@modal_form
@login_required
def account_add(request, pk):
    parish, guild = _guild(request, pk)
    if not money_allowed(request.user, guild, "create"):
        return forbidden(request)
    form = GuildAccountForm(request.POST or None, parish=parish)
    if request.method == "POST" and form.is_valid():
        FinanceAccount.objects.create(parish=parish, guild=guild, **form.cleaned_data)
        record(request.user, "created", "Finance account", form.cleaned_data["name"], guild.name, parish=parish)
        messages.success(request, "Guild account added.")
        return redirect("guilds:detail", pk=guild.pk)
    return _form_page(request, form, "Add guild account", guild, "Save account")


@modal_form
@login_required
def money_add(request, pk):
    parish, guild = _guild(request, pk)
    if not money_allowed(request.user, guild, "create"):
        return forbidden(request)
    form = GuildMoneyForm(request.POST or None, parish=parish, guild=guild)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        category, _ = FinanceCategory.objects.get_or_create(
            parish=parish, kind=data["kind"], name="Guild income" if data["kind"] == "income" else "Guild expense")
        FinanceTransaction.objects.create(parish=parish, category=category, created_by=request.user, updated_by=request.user, **data)
        record(request.user, "created", "Finance transaction", data["description"], guild.name, parish=parish)
        messages.success(request, "Transaction recorded.")
        return redirect("guilds:detail", pk=guild.pk)
    return _form_page(request, form, "Record guild money", guild, "Record")


@modal_form
@login_required
def transfer_to_parish(request, pk):
    parish, guild = _guild(request, pk)
    if not money_allowed(request.user, guild, "create"):
        return forbidden(request)
    with transaction.atomic():
        list(guild.accounts.select_for_update())  # one transfer at a time, so a balance is not spent twice
        form = GuildTransferForm(request.POST or None, parish=parish, guild=guild)
        if request.method == "POST" and form.is_valid():
            data = form.cleaned_data
            ref = uuid.uuid4()
            note = f": {data['note']}" if data["note"] else ""
            for account, kind, name, text in (
                (data["from_account"], "expense", "Transfer to parish", "Transfer to parish"),
                (data["to_account"], "income", "Transfer from guild", f"Transfer from {guild.name}"),
            ):
                category, _ = FinanceCategory.objects.get_or_create(parish=parish, kind=kind, name=name)
                FinanceTransaction.objects.create(
                    parish=parish, account=account, category=category, kind=kind, date=data["date"], amount=data["amount"],
                    description=(text + note)[:255], transfer_ref=ref, created_by=request.user, updated_by=request.user)
            record(request.user, "created", "Guild transfer", guild.name, f"{data['amount']} to {data['to_account'].name}", parish=parish)
            messages.success(request, "Money transferred to the parish.")
            return redirect("guilds:detail", pk=guild.pk)
    return _form_page(request, form, "Transfer to parish", guild, "Transfer")


@login_required
@require_POST
def money_void(request, pk, transaction_pk):
    parish, guild = _guild(request, pk)
    if not money_allowed(request.user, guild, "edit"):
        return forbidden(request)
    item = get_object_or_404(FinanceTransaction, pk=transaction_pk, parish=parish, account__guild=guild, status="posted")
    if item.transfer_ref and not has_permission(request.user, "finance.edit"):
        messages.error(request, "Only the parish treasurer can reverse a transfer to the parish.")
        return redirect("guilds:detail", pk=guild.pk)
    item.void(request.user)
    record(request.user, "deleted", "Finance transaction", item.description, guild.name, parish=parish)
    messages.success(request, "Transaction voided.")
    return redirect("guilds:detail", pk=guild.pk)
