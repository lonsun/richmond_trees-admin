from django.shortcuts import redirect, resolve_url


def remember_listing(request):
    """Remember this listing, with its filters, for the "Back to Listing" links."""
    request.session["listing"] = request.get_full_path()


def back_to_listing(request, default):
    return redirect(request.session.get("listing") or resolve_url(default))


def is_datastar(request):
    return "Datastar-Request" in request.headers


def posted(request):
    """Data for a form: None until it is submitted, which leaves the form unbound."""
    return request.POST if request.method == "POST" else None
