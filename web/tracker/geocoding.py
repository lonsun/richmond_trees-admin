import json
import logging
from decimal import Decimal
from urllib.parse import urlencode
from urllib.request import urlopen

from django.conf import settings

logger = logging.getLogger(__name__)

URL = "https://maps.googleapis.com/maps/api/geocode/json"


def geocode(address):
    """Return (latitude, longitude), or None if Google can't be asked or doesn't know."""
    if not settings.GOOGLE_GEOCODE_KEY:
        logger.warning("GOOGLE_GEOCODE_KEY is not set, so addresses are not geocoded")
        return None
    query = urlencode({"address": address, "key": settings.GOOGLE_GEOCODE_KEY, "language": "en"})
    try:
        with urlopen(f"{URL}?{query}", timeout=3) as response:
            data = json.load(response)
    except (OSError, ValueError) as error:
        logger.warning("Geocoding failed: %s", type(error).__name__)
        return None
    if data.get("status") != "OK":
        logger.warning("Geocoding returned %s", data.get("status"))
        return None
    location = data["results"][0]["geometry"]["location"]
    return tuple(round(Decimal(str(location[key])), 6) for key in ("lat", "lng"))
