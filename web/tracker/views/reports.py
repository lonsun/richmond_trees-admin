from django.conf import settings
from django.shortcuts import render
from django.views.decorators.http import require_safe

from .. import exports
from ..forms import AdoptionRequestsReportForm, PlantingsReportForm
from ..records import search_adoption_requests, search_plantings
from .common import remember_listing


def run_report(request, form_class, search, show):
    """Search with the query string, or show the form again if a value is invalid."""
    form = form_class(request.GET)
    if not form.is_valid():
        return render_form(request, form)
    return show(search(form.cleaned_data))


def render_form(request, form):
    if isinstance(form, PlantingsReportForm):
        context = {"title": "Search for Plantings", "results_url": "plantings_results"}
    else:
        context = {
            "title": "Search for Adoption Requests",
            "results_url": "adoption_requests_results",
        }
    return render(request, "reports/form.html", context | {"form": form})


def render_map(request, markers):
    placed = [m for m in markers if m["lat"] is not None and m["lng"] is not None]
    context = {
        "markers": placed,
        "missing": len(markers) - len(placed),
        "api_key": settings.GOOGLE_MAPS_API_KEY,
    }
    return render(request, "reports/map.html", context)


def coordinates(adoption_request):
    lat, lng = adoption_request.latitude, adoption_request.longitude
    return {
        "lat": None if lat is None else float(lat),
        "lng": None if lng is None else float(lng),
        "address": adoption_request.street_address,
    }


# Plantings


@require_safe
def plantings(request):
    return render_form(request, PlantingsReportForm())


@require_safe
def plantings_results(request):
    def show(results):
        remember_listing(request)
        return render(request, "reports/plantings_results.html", {"plantings": results})

    return run_report(request, PlantingsReportForm, search_plantings, show)


@require_safe
def plantings_csv(request):
    return run_report(request, PlantingsReportForm, search_plantings, exports.plantings)


@require_safe
def plantings_map(request):
    """One marker per address, whose icon counts the trees there."""

    def show(results):
        markers = {}
        for planting in results:
            marker = coordinates(planting.adoption_request)
            key = (marker["lat"], marker["lng"])
            if None in key:
                key = planting.pk
            lines = markers.setdefault(key, marker | {"lines": []})["lines"]
            lines.append(f"{planting.tree} ({planting.placement or 'no placement'})")
        for marker in markers.values():
            count = len(marker["lines"])
            marker["icon"] = f"tree_icon_{count}_16x16.png" if count < 10 else "tree_icon_16x16.png"
        return render_map(request, list(markers.values()))

    return run_report(request, PlantingsReportForm, search_plantings, show)


# Adoption requests


@require_safe
def adoption_requests(request):
    return render_form(request, AdoptionRequestsReportForm())


@require_safe
def adoption_requests_results(request):
    def show(results):
        remember_listing(request)
        context = {"adoption_requests": results}
        return render(request, "reports/adoption_requests_results.html", context)

    return run_report(request, AdoptionRequestsReportForm, search_adoption_requests, show)


@require_safe
def adoption_requests_csv(request):
    return run_report(
        request, AdoptionRequestsReportForm, search_adoption_requests, exports.adoption_requests
    )


@require_safe
def adoption_requests_map(request):
    def show(results):
        return render_map(
            request,
            [
                coordinates(result) | {"lines": [f"Received on: {result.received_on or 'unknown'}"]}
                for result in results
            ],
        )

    return run_report(request, AdoptionRequestsReportForm, search_adoption_requests, show)
