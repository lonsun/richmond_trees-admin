from datetime import timedelta

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.hashers import make_password
from django.contrib.auth.signals import user_logged_in
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.db.models import F, Value
from django.db.models.functions import Coalesce
from django.dispatch import receiver
from django.utils import timezone

from .models import User

# Same limits as Authlogic: 50 failures in a row lock the account for 2 hours.
FAILED_LOGIN_LIMIT = 50
LOCKOUT = timedelta(hours=2)


class Backend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password:
            return None
        try:
            user = User.objects.get_by_natural_key(username)
        except User.DoesNotExist:
            make_password(password)  # take as long as a real check would
            return None
        if self.is_locked(user):
            return None
        if not user.check_password(password):
            # A lockout that has run out starts a new count.
            expired = (user.failed_login_count or 0) >= FAILED_LOGIN_LIMIT
            count = 1 if expired else Coalesce(F("failed_login_count"), Value(0)) + 1
            User.objects.filter(pk=user.pk).update(
                failed_login_count=count, updated_at=timezone.now()
            )
            return None
        return user if self.user_can_authenticate(user) else None

    @staticmethod
    def is_locked(user):
        return (
            (user.failed_login_count or 0) >= FAILED_LOGIN_LIMIT
            and user.updated_at is not None
            and user.updated_at > timezone.now() - LOCKOUT
        )


class ResetTokenGenerator(PasswordResetTokenGenerator):
    """A link stops working once the person signs in or their active flag changes."""

    def _make_hash_value(self, user, timestamp):
        value = super()._make_hash_value(user, timestamp)
        return f"{value}{user.login_count}{user.is_active}"


reset_tokens = ResetTokenGenerator()


def client_ip(request):
    # The proxy in front of the app appends the address it saw last.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return forwarded.split(",")[-1].strip() or request.META.get("REMOTE_ADDR")


@receiver(user_logged_in)
def record_login(sender, request, user, **kwargs):
    user.record_login(client_ip(request))
