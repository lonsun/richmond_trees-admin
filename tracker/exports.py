"""CSV exports, with the same columns and formats as the Rails app."""

import csv
from datetime import datetime, timezone
from decimal import Decimal

from django.http import HttpResponse

ADOPTION_REQUEST_COLUMNS = [
    "id",
    "tree_id",
    "created_at",
    "updated_at",
    "user_id",
    "owner_first_name",
    "owner_last_name",
    "owner_email",
    "owner_phone",
    "city",
    "state",
    "zip_code",
    "spanish_speaker",
    "room_for_tree",
    "concrete_removal",
    "wires",
    "source",
    "received_on",
    "contacted_on",
    "form_sent_to_cor_on",
    "site_assessed_on",
    "number_of_trees",
    "plant_space_width",
    "note",
    "house_number",
    "street_name",
    "completed",
    "latitude",
    "longitude",
    "zone_id",
    "ignore",
    "site_pre_assessed_on",
]


def _format(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    if isinstance(value, Decimal):
        text = f"{value:f}".rstrip("0")
        return text + "0" if text.endswith(".") else text
    return value


def _response(filename, header, rows):
    response = HttpResponse(
        content_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
    writer = csv.writer(response, lineterminator="\n")
    writer.writerow(header)
    writer.writerows([_format(value) for value in row] for row in rows)
    return response


def adoption_requests(results):
    columns = [{"user_id": "created_by_id"}.get(c, c) for c in ADOPTION_REQUEST_COLUMNS]
    rows = ([getattr(request, column) for column in columns] for request in results)
    return _response("adoption_requests.csv", ADOPTION_REQUEST_COLUMNS, rows)


def plantings(results):
    header = [
        "id",
        "planted_on",
        "house_number",
        "street_name",
        "latitude",
        "longitude",
        "placement",
        "tree_common_name",
        "last_maintenance_date",
        "last_status_code",
        "last_note",
    ]
    rows = (
        [
            planting.pk,
            planting.planted_on,
            request.house_number if request else None,
            request.street_name if request else None,
            request.latitude if request else None,
            request.longitude if request else None,
            planting.placement,
            planting.tree and planting.tree.common_name,
            planting.last_maintenance_date,
            planting.last_status_code,
            planting.last_note.note if planting.last_note else "",
        ]
        for planting in results
        for request in [planting.adoption_request]
    )
    return _response("plantings.csv", header, rows)


def zones(results):
    header = ["id", "name", "description"]
    rows = ([getattr(zone, column) for column in header] for zone in results)
    return _response("zones.csv", header, rows)
