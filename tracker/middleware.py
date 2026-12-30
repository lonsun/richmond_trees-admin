from django.contrib import messages
from django.contrib.auth import middleware
from django.shortcuts import redirect


class LoginRequiredMiddleware(middleware.LoginRequiredMiddleware):
    """Every page needs sign-in unless its view is marked login_not_required."""

    def handle_no_permission(self, request, view_func):
        messages.info(request, "You must be logged in to access that page.")
        if request.method == "GET" and "Datastar-Request" not in request.headers:
            return super().handle_no_permission(request, view_func)
        return redirect("login")
