from accounts.forms import OutstationForm, ParishForm  # noqa: F401
from django import forms

from accounts.forms import StyledMixin

from .models import EmailSettings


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
