import json
import re
from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest import mock

from django.test import override_settings

from ..geocoding import geocode
from .base import AppTestCase


class PlantingsReportTests(AppTestCase):
    def ids(self, **params):
        params = {
            "last_status_codes": list("ABCDU"),
            "include_nil_maintenance_records": "yes",
        } | params
        response = self.client.get("/reports/plantings_results.csv", params)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        return {int(line.split(",")[0]) for line in response.content.decode().splitlines()[1:]}

    def test_form_and_results_load(self):
        self.assertContains(self.client.get("/reports/plantings"), "Search for Plantings")
        self.assertContains(self.client.get("/reports/plantings_results"), "( 1 total )")

    def test_invalid_date_shows_the_form_again(self):
        response = self.client.get("/reports/plantings_results?planted_on_from=soon")
        self.assertContains(response, "Enter a valid date")

    def test_empty_terms_match_missing_values(self):
        blank = self.make_planting(
            adoption_request=self.make_request(owner_first_name=None, zip_code=None)
        )
        self.assertEqual(self.ids(), {self.planting.pk, blank.pk})

    def test_text_terms(self):
        self.assertEqual(self.ids(street_name="happy"), set())
        self.assertEqual(self.ids(street_name="happy%"), {self.planting.pk})
        self.assertEqual(self.ids(owner_last_name="JONES", zip_code="948%"), {self.planting.pk})

    def test_dates_zones_trees_and_numbers(self):
        everything = {self.planting.pk}
        self.assertEqual(
            self.ids(planted_on_from="2015-01-01", planted_on_to="2015-01-01"), everything
        )
        self.assertEqual(self.ids(planted_on_from="2015-01-02"), set())
        self.assertEqual(self.ids(zone_ids=[self.zone.pk], tree_id=[self.tree.pk]), everything)
        self.assertEqual(self.ids(house_number_gt=124), set())

    def test_status_and_missing_maintenance(self):
        dead = self.make_planting()
        self.make_maintenance(dead, status_code="F", maintenance_date=date(2016, 3, 1))
        good = self.make_planting()
        self.make_maintenance(good, status_code="B", maintenance_date=date(2017, 3, 1))
        self.assertEqual(self.ids(), {self.planting.pk, good.pk})
        self.assertEqual(self.ids(include_nil_maintenance_records="no"), {good.pk})
        self.assertEqual(self.ids(last_status_codes=[]), {self.planting.pk})
        self.assertEqual(
            self.ids(last_status_codes=["B", "F"], last_maintenance_to="2016-12-31"),
            {self.planting.pk, dead.pk},
        )

    def test_notes(self):
        self.planting.notes.create(note="needs water", ignore=True)
        self.assertEqual(self.ids(), {self.planting.pk})
        self.assertEqual(self.ids(note="%water%"), set())
        self.planting.notes.create(note="Water weekly")
        self.planting.notes.create(note="more water")
        self.assertEqual(self.ids(note="%water%"), {self.planting.pk})

    def test_yes_no_filters(self):
        self.assertEqual(self.ids(stakes_removed="yes"), set())
        self.assertEqual(self.ids(initial_checks_received="no"), {self.planting.pk})


class AdoptionRequestsReportTests(AppTestCase):
    def test_results(self):
        self.make_request(street_name="Undated Way", received_on=None)
        self.make_request(street_name="Done Way", completed=True)
        url = "/reports/adoption_requests_results"
        params = {"completed": "no", "include_nil_received_on": "yes"}
        response = self.client.get(url, params)
        self.assertContains(response, "Undated Way")
        self.assertNotContains(response, "Done Way")
        response = self.client.get(url, params | {"include_nil_received_on": "no"})
        self.assertNotContains(response, "Undated Way")
        csv = self.client.get(
            f"{url}.csv", {"completed": "ignore", "include_nil_received_on": "yes"}
        )
        self.assertEqual(len(csv.content.decode().splitlines()), 4)
        self.assertEqual(self.client.get("/reports/adoption_requests").status_code, 200)


@override_settings(GOOGLE_MAPS_API_KEY="maps-key", GOOGLE_GEOCODE_KEY="geocode-key")
class MapTests(AppTestCase):
    def markers(self, url):
        response = self.client.get(url)
        self.assertContains(response, "maps-key")
        # Google rejects the key if the browser doesn't tell it which site this is.
        self.assertEqual(response["Referrer-Policy"], "strict-origin-when-cross-origin")
        found = re.search(r'<script id="markers"[^>]*>(.*?)</script>', response.content.decode())
        return response, json.loads(found.group(1))

    def test_plantings_are_grouped_by_address(self):
        self.request.latitude, self.request.longitude = Decimal("37.9"), Decimal("-122.3")
        self.request.street_name = "</script><b>"
        self.request.save()
        self.make_planting(placement="front")
        self.make_planting(adoption_request=self.make_request())
        response, markers = self.markers(
            "/reports/plantings_map?include_nil_maintenance_records=yes"
        )
        self.assertEqual(len(markers), 1)
        self.assertEqual(markers[0]["icon"], "tree_icon_2_16x16.png")
        self.assertIn("Bay Laurel (front)", markers[0]["lines"])
        self.assertContains(response, "1 result has no map location")

    def test_adoption_requests(self):
        self.make_request(latitude=Decimal("37.9"), longitude=Decimal("-122.3"))
        _, markers = self.markers("/reports/adoption_requests_map")
        self.assertEqual(markers[0]["lines"], ["Received on: 2015-01-01"])

    @mock.patch("tracker.geocoding.urlopen")
    def test_geocode(self, urlopen):
        location = {"lat": 37.93575912, "lng": -122.3475}
        result = {"status": "OK", "results": [{"geometry": {"location": location}}]}
        urlopen.return_value.__enter__.return_value = BytesIO(json.dumps(result).encode())
        self.assertEqual(geocode("1 Main St"), (Decimal("37.935759"), Decimal("-122.3475")))
        self.assertIn("address=1+Main+St", urlopen.call_args.args[0])
        urlopen.return_value.__enter__.return_value = BytesIO(b'{"status": "ZERO_RESULTS"}')
        self.assertIsNone(geocode("nowhere"))
        urlopen.side_effect = TimeoutError
        self.assertIsNone(geocode("slow"))
