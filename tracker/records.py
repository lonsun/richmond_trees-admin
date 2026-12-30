"""Queries behind the listings, reports and CSV exports."""

from django.db.models import Exists, OuterRef, Prefetch, Q

from .models import AdoptionRequest, Note, Planting


def with_details(plantings):
    """Load everything a plantings table shows, to avoid a query per row."""
    notes = Note.objects.active().select_related("created_by").order_by("id")
    return plantings.select_related("adoption_request__zone", "tree").prefetch_related(
        Prefetch("notes", queryset=notes, to_attr="active_notes")
    )


def _in_range(field, start, end, include_empty):
    query = Q(**{f"{field}__isnull": False})
    if start:
        query &= Q(**{f"{field}__gte": start})
    if end:
        query &= Q(**{f"{field}__lte": end})
    if include_empty:
        query |= Q(**{f"{field}__isnull": True})
    return query


def _filled(filters):
    """Drop search terms the person left empty."""
    return {key: value for key, value in filters.items() if value not in (None, "")}


def _yes_no(field, value):
    return {field: value == "yes"} if value in ("yes", "no") else {}


def search_plantings(p):
    include_empty = p["include_nil_maintenance_records"] != "no"
    results = Planting.objects.active().filter(
        _in_range("planted_on", p["planted_on_from"], p["planted_on_to"], False),
        _in_range(
            "last_maintenance_date",
            p["last_maintenance_from"],
            p["last_maintenance_to"],
            include_empty,
        ),
        adoption_request__isnull=False,
        tree__isnull=False,
        **_filled(
            {
                "adoption_request__owner_first_name__ilike": p["owner_first_name"],
                "adoption_request__owner_last_name__ilike": p["owner_last_name"],
                "adoption_request__street_name__ilike": p["street_name"],
                "adoption_request__zip_code__ilike": p["zip_code"],
                "adoption_request__house_number__gte": p["house_number_gt"],
                "adoption_request__house_number__lte": p["house_number_lt"],
            }
        ),
        **_yes_no("stakes_removed", p["stakes_removed"]),
        **_yes_no("initial_checks_received", p["initial_checks_received"]),
    )
    status = Q(last_status_code__in=p["last_status_codes"])
    if include_empty or not p["last_status_codes"]:
        status |= Q(last_status_code__isnull=True)
    results = results.filter(status)
    if p["zone_ids"]:
        results = results.filter(adoption_request__zone__in=p["zone_ids"])
    if p["tree_id"]:
        results = results.filter(tree__in=p["tree_id"])
    if p["note"]:
        matching = Note.objects.active().filter(planting=OuterRef("pk"), note__ilike=p["note"])
        results = results.filter(Exists(matching))
    return with_details(results).order_by(
        "adoption_request__zone_id",
        "adoption_request__street_name",
        "adoption_request__house_number",
        "id",
    )


def search_adoption_requests(p):
    results = AdoptionRequest.objects.active().filter(
        _in_range(
            "received_on",
            p["received_on_from"],
            p["received_on_to"],
            p["include_nil_received_on"] != "no",
        ),
        **_filled(
            {
                "street_name__ilike": p["street_name"],
                "zip_code__ilike": p["zip_code"],
                "house_number__gte": p["house_number_gt"],
                "house_number__lte": p["house_number_lt"],
            }
        ),
        **_yes_no("completed", p["completed"]),
    )
    if p["zone_ids"]:
        results = results.filter(zone__in=p["zone_ids"])
    return results.select_related("tree").order_by("zone_id", "street_name", "house_number", "id")
