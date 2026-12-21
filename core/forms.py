from accounts.models import Role, User
from accounts.forms import OutstationForm, ParishForm  # noqa: F401
from django import forms

from accounts.forms import StyledMixin

from .models import Diocese, EmailSettings, Parish


class NewParishForm(StyledMixin, forms.Form):
    name = forms.CharField(label="Parish name", max_length=120)
    diocese = forms.CharField(max_length=120, required=False)

    def __init__(self, *args, instance=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance = instance

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if Parish.objects.filter(name__iexact=name).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise forms.ValidationError("That parish already exists.")
        return name


class AccountForm(StyledMixin, forms.Form):
    email = forms.EmailField()
    first_name = forms.CharField(max_length=80, required=False)
    last_name = forms.CharField(max_length=80, required=False)

    def clean(self):
        data = super().clean()
        email = (data.get("email") or "").lower()
        data["user"] = User.objects.filter(email=email).first()
        if email and not data["user"] and not (data.get("first_name") and data.get("last_name")):
            self.add_error("first_name", "Enter the first and last name for a new account.")
        return data


class OverseerForm(AccountForm):
    diocese = forms.ModelChoiceField(Diocese.objects.all())


class MemberForm(AccountForm):
    role = forms.ModelChoiceField(Role.objects.none())

    def __init__(self, *args, parish, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].queryset = Role.available(parish)
        self.fields["role"].empty_label = "Choose a role"


class EmailSettingsForm(StyledMixin, forms.ModelForm):
    password = forms.CharField(
        label="Password",
        required=False,
        strip=False,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = EmailSettings
        fields = ["host", "port", "security", "username", "from_name", "from_email"]
        labels = {"host": "Mail server", "port": "Port", "security": "Encryption", "username": "Username", "from_name": "Sender name", "from_email": "Sender email"}

    def clean(self):
        data = super().clean()
        if data.get("host") and not data.get("from_email"):
            self.add_error("from_email", "Enter the address emails are sent from.")
        return data

    def save(self, commit=True):
        conf = super().save(commit=False)
        if self.cleaned_data.get("password"):
            conf.set_password(self.cleaned_data["password"])
        if not conf.host:
            conf.set_password("")
        if commit:
            conf.save()
        return conf
