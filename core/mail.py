from django.conf import settings
from django.core.mail import get_connection
from django.core.mail.backends.base import BaseEmailBackend
from django.core.mail.backends.smtp import EmailBackend as SMTPBackend
from django.db.utils import DatabaseError

from .models import EmailSettings

TIMEOUT = 15


def saved_settings():
    try:
        conf = EmailSettings.objects.filter(pk=1).first()
    except DatabaseError:
        return None
    return conf if conf and conf.is_configured else None


class ConfiguredEmailBackend(BaseEmailBackend):
    def __init__(self, fail_silently=False, **kwargs):
        super().__init__(fail_silently=fail_silently, **kwargs)
        self.conf = saved_settings()
        if self.conf:
            self.inner = SMTPBackend(
                host=self.conf.host,
                port=self.conf.port,
                username=self.conf.username,
                password=self.conf.password,
                use_tls=self.conf.security == EmailSettings.SECURITY_TLS,
                use_ssl=self.conf.security == EmailSettings.SECURITY_SSL,
                timeout=TIMEOUT,
                fail_silently=fail_silently,
            )
        else:
            self.inner = get_connection(settings.FALLBACK_EMAIL_BACKEND, fail_silently=fail_silently)

    def open(self):
        return self.inner.open()

    def close(self):
        return self.inner.close()

    def send_messages(self, email_messages):
        if self.conf:
            for message in email_messages:
                if not message.from_email or message.from_email == settings.DEFAULT_FROM_EMAIL:
                    message.from_email = self.conf.from_address
        return self.inner.send_messages(email_messages)
