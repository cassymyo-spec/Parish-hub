from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import ValidationError


class FastModelBackend(ModelBackend):
    """Same as ModelBackend, but fetches role and parish in the same query as the user."""

    def get_user(self, user_id):
        User = get_user_model()
        try:
            user = User._default_manager.select_related("role", "parish").get(pk=user_id)
        except (User.DoesNotExist, ValidationError, ValueError, TypeError):
            return None
        return user if self.user_can_authenticate(user) else None
