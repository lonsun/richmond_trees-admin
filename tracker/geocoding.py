import json
import logging
from decimal import Decimal
from urllib.parse import urlencode
from urllib.request import urlopen

from django.conf import settings

logger = logging.getLogger(__name__)

URL = "https://maps.googleapis.com/maps/api/geocode/json"


REASONS = {
    "REQUEST_DENIED": (
        "Google refused the request. Check that GOOGLE_GEOCODE_KEY is right, that the Geocoding "
        "API is turned on for it, and that the key has no website restriction."
    ),
    "OVER_QUERY_LIMIT": "Google says the key is over its limit, or billing is not turned on.",
    "OVER_DAILY_LIMIT": "Google says the key is over its limit, or billing is not turned on.",
    "ZERO_RESULTS": "Google does not know the address.",
}


def look_up(address):
    """Return ((latitude, longitude), None), or (None, the reason there is no location)."""
    if not settings.GOOGLE_GEOCODE_KEY:
        logger.warning("GOOGLE_GEOCODE_KEY is not set, so addresses are not geocoded")
        return None, "GOOGLE_GEOCODE_KEY is not set."
    query = urlencode({"address": address, "key": settings.GOOGLE_GEOCODE_KEY, "language": "en"})
    try:
        with urlopen(f"{URL}?{query}", timeout=3) as response:
            data = json.load(response)
    except (OSError, ValueError) as error:
        name = type(error).__name__
        logger.warning("Geocoding failed: %s", name)
        return None, f"Could not get an answer from Google ({name})."
    status = data.get("status")
    if status != "OK":
        logger.warning("Geocoding returned %s", status)
        reason = REASONS.get(status, "Google could not look up the address.")
        detail = data.get("error_message")
        return None, f"{reason} Its answer was {status}{f': {detail}' if detail else '.'}"
    location = data["results"][0]["geometry"]["location"]
    return tuple(round(Decimal(str(location[key])), 6) for key in ("lat", "lng")), None


def geocode(address):
    """Return (latitude, longitude), or None if Google can't be asked or doesn't know."""
    return look_up(address)[0]
