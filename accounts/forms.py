from email.utils import formataddr
from collections import Counter

from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, SetPasswordForm
from django.contrib.auth.forms import PasswordResetForm as BasePasswordResetForm

from core.mail import saved_settings
from core.models import Outstation, Parish

from .models import Role, User
from .permissions import ALL_CODES
from . import throttle
from .services import is_last_admin


class StyledMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple, forms.RadioSelect)):
                continue
            css = "select" if isinstance(widget, forms.Select) else "input"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css}".strip()


class LoginForm(StyledMixin, AuthenticationForm):
    username = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    remember_me = forms.BooleanField(required=False, label="Keep me signed in on this device")
    error_messages = {
        "invalid_login": "Email or password is incorrect.",
        "inactive": "This account is deactivated. Contact your parish administrator.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()

    def clean(self):
        email = self.cleaned_data.get("username")
        ip = throttle.client_ip(self.request)
        if email:
            wait = throttle.locked_seconds(email, ip)
            if wait:
                minutes = max(1, -(-wait // 60))
                raise forms.ValidationError(
                    f"Too many attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}, "
                    "or reset your password.",
                    code="locked",
                )
        try:
            data = super().clean()
        except forms.ValidationError:
            if email:
                throttle.register_failure(email, ip)
            raise
        if email:
            throttle.clear(email, ip)
        return data


class PasswordResetForm(StyledMixin, BasePasswordResetForm):
    email = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autocomplete": "email"}))

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email, html_email_template_name=None):
        conf, parish = saved_settings(), context["user"].parish
        if conf and parish:
            from_email = formataddr((parish.name, conf.from_email))
        super().send_mail(subject_template_name, email_template_name, context, from_email, to_email, html_email_template_name)


class ResetConfirmForm(StyledMixin, SetPasswordForm):
    pass


class ChangePasswordForm(StyledMixin, PasswordChangeForm):
    pass


class ProfileForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "phone"]


DEFAULT_POSITIONS = [
    "Parish Secretary",
    "Chairperson",
    "Treasurer",
    "Catechist",
    "Choir Director",
    "Sacristan",
    "Parish Administrator",
    "Youth Coordinator",
]


class UserForm(StyledMixin, forms.ModelForm):
    new_role_name = forms.CharField(
        required=False,
        max_length=60,
        label="Role name",
        widget=forms.TextInput(attrs={"placeholder": "Catechist"}),
    )
    new_role_from = forms.ModelChoiceField(
        queryset=Role.objects.none(), required=False, label="Start from", empty_label="No permissions yet"
    )

    class Meta:
        model = User
        fields = [
            "first_name",
            "last_name",
            "email",
            "phone",
            "user_type",
            "clergy_title",
            "position",
            "role",
            "main_church_access",
            "outstations",
            "is_active",
        ]
        widgets = {
            "outstations": forms.CheckboxSelectMultiple,
            "role": forms.RadioSelect,
            "clergy_title": forms.RadioSelect,
            "user_type": forms.RadioSelect,
        }

    def __init__(self, *args, actor, parish, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        self.parish = parish
        self.created_role = None
        self._new_role = None
        editing_self = bool(self.instance.pk and self.instance.pk == actor.pk)

        self.fields["user_type"].choices = list(User.USER_TYPES)
        self.fields["user_type"].required = False
        self.fields["user_type"].initial = self.instance.user_type if self.instance.pk else "staff"
        self.fields["clergy_title"].choices = list(User.CLERGY_TITLES)
        self.fields["clergy_title"].required = False
        self.fields["position"].widget.attrs["placeholder"] = "Pick one or type a new position"
        self.fields["position"].widget.attrs["autocomplete"] = "off"
        self.fields["position"].widget.attrs["list"] = "position-suggestions"
        self.fields["outstations"].queryset = (
            Outstation.objects.filter(parish=parish, is_active=True) if parish else Outstation.objects.none()
        )
        self.fields["outstations"].required = False

        assignable = [r.pk for r in Role.available(parish) if actor.can_assign(r)]
        roles = Role.objects.filter(pk__in=assignable)
        self.fields["role"].queryset = roles
        self.fields["role"].required = False
        self.fields["role"].empty_label = None

        from access_control.policies import has_permission
        self.can_create_role = has_permission(actor, "roles.create") and not editing_self
        if self.can_create_role:
            self.fields["new_role_from"].queryset = roles
            default = roles.filter(name="Read only").first()
            if default and not self.is_bound:
                self.initial.setdefault("new_role_from", default.pk)
        else:
            del self.fields["new_role_name"]
            del self.fields["new_role_from"]

        if self.instance.membership:
            self.initial["outstations"] = list(self.instance.membership.outstations.all())

        used = []
        if parish:
            used = (
                User.objects.filter(memberships__parish=parish).exclude(user_type="clergy")
                .exclude(position="")
                .values_list("position", flat=True)
            )
        ordered = [p for p, _ in Counter(v.strip() for v in used if v.strip()).most_common()]
        seen = {p.lower() for p in ordered}
        ordered += [d for d in DEFAULT_POSITIONS if d.lower() not in seen]
        self.position_suggestions = ordered[:8]

        if editing_self:
            self.fields["role"].disabled = True
            self.fields["is_active"].disabled = True
            if self.instance.role_id and self.instance.role not in roles:
                self.fields["role"].queryset = Role.objects.filter(pk=self.instance.role_id)

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def clean(self):
        data = super().clean()
        data["user_type"] = data.get("user_type") or "staff"
        if data["user_type"] == "clergy":
            if not data.get("clergy_title"):
                self.add_error("clergy_title", "Select a clergy title.")
            data["position"] = ""
        else:
            data["clergy_title"] = ""
            data["position"] = (data.get("position") or "").strip()

        new_name = (data.get("new_role_name") or "").strip()
        if new_name:
            if Role.available(self.parish).filter(name__iexact=new_name).exists():
                self.add_error("new_role_name", "A role with this name already exists.")
            else:
                template = data.get("new_role_from")
                codes = sorted(template.codes) if template else []
                if not self.actor.is_parish_admin and not set(codes) <= self.actor.permission_codes:
                    self.add_error("new_role_from", "You can only copy permissions you hold yourself.")
                else:
                    self._new_role = (new_name, codes)
        elif not data.get("role"):
            self.add_error("role", "Select a role or create a new one.")

        if self.instance.pk:
            role = None if self._new_role else (data.get("role") or self.instance.role)
            active = data.get("is_active", self.instance.is_active)
            will_lose_admin = not active or not (role and role.grants_all)
            if will_lose_admin and is_last_admin(self.instance):
                self.add_error(None, "This is the only active Parish Admin. Assign another admin first.")
        return data

    def _save_m2m(self):
        super()._save_m2m()
        for membership in self.instance.memberships.filter(parish=self.instance.parish):
            membership.outstations.set(self.cleaned_data["outstations"])

    def save(self, commit=True):
        user = super().save(commit=False)
        if not user.parish_id:
            user.parish = self.parish
        if self._new_role:
            name, codes = self._new_role
            self.created_role = Role.objects.create(parish=self.parish, name=name, permissions=codes)
            user.role = self.created_role
        if commit:
            user.save()
            self.save_m2m()
        return user


class RoleForm(StyledMixin, forms.ModelForm):
    perm = forms.MultipleChoiceField(
        required=False, choices=[(c, c) for c in ALL_CODES], widget=forms.CheckboxSelectMultiple
    )

    class Meta:
        model = Role
        fields = ["name", "description"]

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        if self.instance.pk:
            self.initial["perm"] = sorted(self.instance.codes)
            if self.instance.is_system:
                self.fields["name"].disabled = True
            if self.instance.grants_all:
                self.fields["perm"].disabled = True

    def clean_perm(self):
        if self.instance.grants_all:
            return sorted(self.instance.codes)
        codes = set(self.cleaned_data["perm"])
        if not self.actor.is_parish_admin:
            extra = codes - self.actor.permission_codes
            if extra:
                raise forms.ValidationError("You can only grant permissions you hold yourself.")
        return sorted(codes)

    def save(self, commit=True):
        role = super().save(commit=False)
        if not role.grants_all:
            role.permissions = self.cleaned_data["perm"]
        if commit:
            role.save()
        return role

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        parish = self.instance.parish if self.instance.parish_id else self.actor.parish
        clashes = Role.available(parish).filter(name__iexact=name).exclude(pk=self.instance.pk)
        if self.instance.is_system:
            clashes = clashes.exclude(parish=None)
        if clashes.exists():
            raise forms.ValidationError("A role with this name already exists.")
        return name


class ParishForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Parish
        fields = ["name", "address", "phone", "email"]


class OutstationForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Outstation
        fields = ["name", "code", "is_active"]

    def __init__(self, *args, parish, **kwargs):
        super().__init__(*args, **kwargs)
        self.parish = parish
        self.fields["code"].required = False

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        clash = Outstation.objects.filter(parish=self.parish, name__iexact=name).exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("This parish already has an outstation with that name.")
        return name

    def save(self, commit=True):
        station = super().save(commit=False)
        station.parish = self.parish
        if commit:
            station.save()
        return station
