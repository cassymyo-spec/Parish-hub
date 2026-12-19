from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from accounts.permissions import require
from accounts.services import current_parish, record
from people.models import Congregant
from .models import Guild, GuildMembership
from .forms import GuildForm, AddMemberForm, TransferForm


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
    if q: qs = qs.filter(Q(name__icontains=q) | Q(patron__icontains=q) | Q(leader__icontains=q))
    if age: qs = qs.filter(age_group=age)
    return render(request, "guilds/list.html", {"guilds": qs, "q": q, "age": age, "age_groups": Guild.AGE_GROUPS})

@require("guilds.create")
def guild_create(request):
    parish = parish_or_none(request.user)
    form = GuildForm(request.POST or None, user=request.user, parish=parish)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False); obj.parish = parish; obj.save()
        record(request.user, "created", "Guild", obj.name, parish=parish)
        messages.success(request, "Guild created.")
        return redirect("guilds:detail", pk=obj.pk)
    return render(request, "guilds/form.html", {"form": form, "heading": "Create guild"})

@require("guilds.edit")
def guild_edit(request, pk):
    parish = parish_or_none(request.user); obj = get_object_or_404(Guild, parish=parish, pk=pk)
    form = GuildForm(request.POST or None, instance=obj, user=request.user, parish=parish)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, "Guild updated."); return redirect("guilds:detail", pk=obj.pk)
    return render(request, "guilds/form.html", {"form": form, "heading": "Edit guild", "guild": obj})

@require("guilds.view")
def guild_detail(request, pk):
    parish = parish_or_none(request.user); guild = get_object_or_404(Guild, parish=parish, pk=pk)
    memberships = guild.memberships.filter(status="active").select_related("congregant").order_by("congregant__last_name", "congregant__first_name")
    history = guild.memberships.exclude(status="active").select_related("congregant").order_by("-ended_on")[:30]
    return render(request, "guilds/detail.html", {"guild": guild, "memberships": memberships, "history": history})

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
    return render(request, "guilds/member_form.html", {"form": form, "guild": guild, "heading": "Add congregant"})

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
    return render(request, "guilds/member_form.html", {"form": form, "guild": membership.guild, "heading": "Transfer congregant", "membership": membership})

@require("guilds.edit")
def member_leave(request, membership_pk):
    parish = parish_or_none(request.user)
    membership = get_object_or_404(GuildMembership, parish=parish, pk=membership_pk, status="active")
    if request.method == "POST":
        membership.status = GuildMembership.LEFT; membership.ended_on = timezone.localdate(); membership.save()
        messages.success(request, "Guild membership ended. The congregant record remains unchanged.")
    return redirect("guilds:detail", pk=membership.guild_id)
