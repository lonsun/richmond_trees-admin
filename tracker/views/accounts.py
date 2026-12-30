import logging
from smtplib import SMTPException

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.forms import AuthenticationForm, SetPasswordForm
from django.core.mail import send_mail
from django.db.models import ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.decorators.http import require_POST, require_safe

from ..auth import reset_tokens
from ..forms import BootstrapMixin, OwnUserForm, UserForm
from ..models import User
from .common import back_to_listing, posted, remember_listing

logger = logging.getLogger(__name__)


def send_password_link(request, user, kind):
    """Email a link for choosing a password. Returns False if it could not be sent."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    path = reverse("password_reset_confirm", args=[uid, reset_tokens.make_token(user)])
    context = {"url": request.build_absolute_uri(path), "activation": kind == "activation"}
    subject = "Activate Your Account" if kind == "activation" else "Password Reset Instructions"
    try:
        send_mail(
            f"Richmond Trees - {subject}",
            render_to_string("email/password_link.txt", context),
            None,
            [user.email],
            html_message=render_to_string("email/password_link.html", context),
        )
    except (SMTPException, OSError):
        logger.exception("Could not email user %s", user.pk)
        return False
    return True


# Signing in and out


class LoginForm(BootstrapMixin, AuthenticationForm):
    error_messages = {
        "invalid_login": "The username or password is wrong, or the account is not active.",
        "inactive": "This account is not active.",
    }


class Login(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class Logout(auth_views.LogoutView):
    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.success(request, "Logout successful!")
        return response


@login_not_required
def request_password_reset(request):
    name = request.POST.get("username", "").strip()
    if not name:
        return render(request, "accounts/password_reset.html")
    # Someone who was deactivated can't let themselves back in: only the button on the
    # user's page (user_send_password_reset) works for inactive accounts.
    users = User.objects.filter(Q(username__iexact=name) | Q(email__iexact=name), is_active=True)
    for user in users:
        send_password_link(request, user, "reset")
    messages.info(
        request,
        f"If an active account matches \u201c{name}\u201d, password reset instructions "
        "have been emailed to it.",
    )
    return redirect("login")


class NewPasswordForm(BootstrapMixin, SetPasswordForm):
    def save(self, commit=True):
        self.user.is_active = True
        self.user.password_salt = ""
        return super().save(commit)


@method_decorator(login_not_required, name="dispatch")
class PasswordResetConfirm(auth_views.PasswordResetConfirmView):
    """Choose a password from an emailed link, which also activates a new account."""

    template_name = "accounts/password_reset_confirm.html"
    form_class = NewPasswordForm
    token_generator = reset_tokens
    post_reset_login = True
    success_url = reverse_lazy("home")

    def form_valid(self, form):
        messages.success(self.request, "Your password was successfully updated")
        return super().form_valid(form)


# Managing users


@require_safe
def user_list(request):
    remember_listing(request)
    return render(request, "accounts/user_list.html", {"users": User.objects.order_by("id")})


@require_safe
def user_detail(request, pk):
    return render(request, "accounts/user_detail.html", {"object": get_object_or_404(User, pk=pk)})


def user_new(request):
    form = UserForm(posted(request))
    if form.is_valid():
        form.instance.set_unusable_password()
        user = form.save()
        if send_password_link(request, user, "activation"):
            messages.success(request, "User created and activation email sent.")
        else:
            messages.error(
                request,
                "User created, but the activation email could not be sent. "
                "Edit the user and press Reset Password to try again.",
            )
        return redirect("user_detail", user.pk)
    return render(request, "form.html", {"form": form, "title": "Create a New User"})


def user_edit(request, pk):
    user = get_object_or_404(User, pk=pk)
    is_self = user == request.user
    form = (OwnUserForm if is_self else UserForm)(posted(request), instance=user)
    if form.is_valid():
        form.save()
        if is_self:
            update_session_auth_hash(request, user)
        messages.success(request, "User was successfully updated.")
        return redirect("user_detail", pk)
    return render(
        request,
        "accounts/user_edit.html",
        {"form": form, "title": "Edit User", "object": user, "is_self": is_self},
    )


@require_POST
def user_send_password_reset(request, pk):
    user = get_object_or_404(User, pk=pk)
    if send_password_link(request, user, "reset"):
        messages.success(request, "Password reset instructions have been emailed.")
    else:
        messages.error(request, "The password reset email could not be sent.")
    return redirect("user_detail", pk)


@require_POST
def user_delete(request, pk):
    user = get_object_or_404(User, pk=pk)
    try:
        user.delete()
    except ProtectedError:
        messages.error(
            request,
            "User cannot be deleted because other records were created by them. "
            "Edit the user and untick Active instead.",
        )
        return redirect("user_list")
    messages.success(request, "User was deleted.")
    return back_to_listing(request, "user_list")
