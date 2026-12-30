from datetime import date, datetime, timezone
from decimal import Decimal
from unittest import mock

from django.db import connection
from django.test.utils import CaptureQueriesContext

from ..models import AdoptionRequest, Planting, Tree, User, Zone
from ..templatetags.tracker import show
from .base import DATASTAR, AppTestCase


class ModelTests(AppTestCase):
    def test_address_and_owner(self):
        self.assertEqual(str(self.request), "123 Happy St., Richmond, CA, 94804 | Bob Jones")
        self.assertEqual(AdoptionRequest(owner_last_name="Jones").owner_full_name, "Jones")
        self.assertEqual(AdoptionRequest().full_address, "")

    def test_timestamps_are_stored_as_utc_without_a_time_zone(self):
        moment = datetime(2020, 7, 1, 19, 30, tzinfo=timezone.utc)
        Tree.objects.filter(pk=self.tree.pk).update(created_at=moment)
        with connection.cursor() as cursor:
            cursor.execute("select created_at from trees where id = %s", [self.tree.pk])
            self.assertEqual(cursor.fetchone()[0], datetime(2020, 7, 1, 19, 30))
        self.tree.refresh_from_db()
        self.assertEqual(self.tree.created_at, moment)
        self.assertEqual(show(self.tree.created_at), "2020-07-01 12:30:00")
        self.assertTrue(Tree.objects.filter(created_at__lte=moment).exists())

    def test_planting_follows_its_latest_maintenance_record(self):
        self.make_maintenance(maintenance_date=date(2016, 5, 1), status_code="B")
        latest = self.make_maintenance(maintenance_date=date(2017, 5, 1), status_code="C")
        self.planting.refresh_from_db()
        self.assertEqual(self.planting.last_status_code, "C")
        latest.soft_delete()
        self.planting.refresh_from_db()
        self.assertEqual(self.planting.last_maintenance_date, date(2016, 5, 1))

    def test_deleted_notes_are_not_the_last_note(self):
        self.planting.notes.create(note="keep")
        self.planting.notes.create(note="gone", ignore=True)
        self.assertEqual(self.planting.last_note.note, "keep")


class TreeAndZoneTests(AppTestCase):
    def test_pages_load(self):
        for path in (
            "/trees", "/trees/new", f"/trees/{self.tree.pk}", f"/trees/{self.tree.pk}/edit",
            "/zones", "/zones/new", f"/zones/{self.zone.pk}", f"/zones/{self.zone.pk}/edit",
            "/zones.csv",
        ):  # fmt: skip
            self.assertEqual(self.client.get(path).status_code, 200, path)

    def test_create_and_edit(self):
        self.client.post("/trees/new", {"common_name": "Oak"})
        tree = Tree.objects.get(common_name="Oak")
        self.assertEqual(tree.created_by, self.user)
        self.client.post(f"/trees/{tree.pk}/edit", {"common_name": "Live Oak"})
        self.assertTrue(Tree.objects.filter(common_name="Live Oak").exists())
        self.assertContains(self.client.post("/trees/new", {}), "This field is required")

    def test_delete_only_when_unused(self):
        for model, used, path in ((Tree, self.tree, "trees"), (Zone, self.zone, "zones")):
            response = self.client.post(f"/{path}/{used.pk}/delete", follow=True)
            self.assertContains(response, "cannot be deleted")
            unused = model.objects.create()
            self.assertRedirects(self.client.post(f"/{path}/{unused.pk}/delete"), f"/{path}")
            self.assertFalse(model.objects.filter(pk=unused.pk).exists())


@mock.patch("tracker.geocoding.geocode", return_value=(Decimal("12.345678"), Decimal("-98.7")))
class AdoptionRequestTests(AppTestCase):
    FORM = {
        "received_on": "2015-01-01",
        "house_number": "123",
        "street_name": "Happy St.",
        "city": "Richmond",
        "state": "CA",
        "zip_code": "94804",
    }

    def test_list_filters_completed_and_deleted(self, geocode):
        self.make_request(street_name="Completed Way", completed=True)
        self.make_request(street_name="Deleted Way", ignore=True)
        self.make_request(street_name="Legacy Way", ignore=None)
        response = self.client.get("/adoption_requests")
        self.assertContains(response, "Happy St.")
        self.assertContains(response, "Legacy Way")
        self.assertNotContains(response, "Completed Way")
        response = self.client.get("/adoption_requests?include_completed=on", headers=DATASTAR)
        self.assertContains(response, "Completed Way")
        self.assertNotContains(response, "Deleted Way")
        self.assertNotContains(response, "<html")

    def test_create_geocodes_the_address(self, geocode):
        self.client.post("/adoption_requests/new", self.FORM)
        geocode.assert_called_once_with("123 Happy St., Richmond, CA, 94804")
        created = AdoptionRequest.objects.latest("id")
        self.assertEqual(created.latitude, Decimal("12.345678"))
        self.assertEqual(created.created_by, self.user)

    def test_edit_geocodes_only_when_the_address_changes(self, geocode):
        url = f"/adoption_requests/{self.request.pk}/edit"
        # The first save has no location yet, so it looks the address up.
        self.client.post(url, self.FORM)
        geocode.assert_called_once()
        geocode.reset_mock()
        self.client.post(url, self.FORM | {"wires": "on"})
        geocode.assert_not_called()
        self.client.post(url, self.FORM | {"house_number": "999"})
        geocode.assert_called_once()

    def test_saves_without_a_location_when_geocoding_fails(self, geocode):
        geocode.return_value = None
        response = self.client.post("/adoption_requests/new", self.FORM, follow=True)
        self.assertContains(response, "successfully created")
        self.assertContains(response, "could not be found on the map")
        created = AdoptionRequest.objects.latest("id")
        geocode.return_value = (Decimal("12.345678"), Decimal("-98.765432"))
        self.client.post(f"/adoption_requests/{created.pk}/edit", self.FORM)
        created.refresh_from_db()
        self.assertEqual(created.latitude, Decimal("12.345678"))

    def test_only_a_changed_email_is_checked(self, geocode):
        legacy = self.make_request(owner_email="bob@example")
        url = f"/adoption_requests/{legacy.pk}/edit"
        form = self.FORM | {"owner_email": "bob@example"}
        self.assertRedirects(
            self.client.post(url, form | {"wires": "on"}), f"/adoption_requests/{legacy.pk}"
        )
        legacy.refresh_from_db()
        self.assertTrue(legacy.wires)
        self.assertEqual(legacy.owner_email, "bob@example")
        response = self.client.post(url, form | {"owner_email": "bob@other"})
        self.assertContains(response, "Enter a valid email address.")
        response = self.client.post("/adoption_requests/new", form)
        self.assertContains(response, "Enter a valid email address.")

    def test_edit_keeps_a_city_other_than_richmond(self, geocode):
        other = self.make_request(city="El Cerrito")
        response = self.client.get(f"/adoption_requests/{other.pk}/edit")
        self.assertContains(response, 'value="El Cerrito"')
        self.assertContains(self.client.get("/adoption_requests/new"), 'value="Richmond"')

    def test_delete_hides_but_keeps_the_record(self, geocode):
        path = f"/adoption_requests/{self.request.pk}"
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertRedirects(self.client.post(f"{path}/delete"), "/adoption_requests")
        self.request.refresh_from_db()
        self.assertTrue(self.request.ignore)
        for page in (path, f"{path}/edit"):
            self.assertEqual(self.client.get(page).status_code, 404)
        planting = f"/plantings/{self.planting.pk}"
        self.assertEqual(self.client.get(planting).status_code, 200)
        self.assertContains(self.client.get(f"{planting}/edit"), "123 Happy St.")

    def test_invalid_form(self, geocode):
        self.assertContains(self.client.post("/adoption_requests/new", {}), "is required")


class PlantingTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.path = f"/plantings/{self.planting.pk}"

    def test_pages_load_with_missing_optional_data(self):
        bare = self.make_request(zone=None, tree=None, created_by=None)
        planting = self.make_planting(adoption_request=bare, planted_on=None, created_by=None)
        for path in ("/plantings", "/plantings/new", self.path, f"/plantings/{planting.pk}",
                     f"{self.path}/edit", f"/adoption_requests/{bare.pk}"):  # fmt: skip
            self.assertEqual(self.client.get(path).status_code, 200, path)

    def test_list_does_not_query_per_row(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self.client.get("/plantings")
            return len(queries)

        before = count()
        for _ in range(3):
            self.make_planting().notes.create(note="x", created_by=self.user)
        self.planting.notes.create(note="x", created_by=self.user)
        self.assertLessEqual(count(), before + 1)

    def test_create_edit_delete(self):
        data = {
            "adoption_request": self.request.pk,
            "tree": self.tree.pk,
            "planted_on": "2020-02-03",
        }
        self.client.post("/plantings/new", data)
        planting = Planting.objects.latest("id")
        self.assertEqual(planting.planted_on, date(2020, 2, 3))
        path = f"/plantings/{planting.pk}"
        self.client.post(f"{path}/edit", data | {"initial_checks_received": "on"})
        planting.refresh_from_db()
        self.assertTrue(planting.initial_checks_received)
        self.assertRedirects(self.client.post(f"{path}/delete"), "/plantings")
        self.assertTrue(Planting.objects.filter(pk=planting.pk, ignore=True).exists())
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_csv(self):
        self.request.latitude = Decimal("37.930000")
        self.request.save()
        self.planting.notes.create(note='a "hi", twice')
        lines = self.client.get("/plantings.csv").content.decode().splitlines()
        self.assertTrue(lines[0].startswith("id,planted_on,house_number"))
        self.assertEqual(
            lines[1],
            f'{self.planting.pk},2015-01-01,123,Happy St.,37.93,,,Bay Laurel,,,"a ""hi"", twice"',
        )

    def test_home_search(self):
        self.assertRedirects(self.client.get(f"/home?planting_id={self.planting.pk}"), self.path)
        for missing in ("999999999999", "x"):
            response = self.client.get(f"/home?planting_id={missing}")
            self.assertContains(response, "no planting")

    def test_add_note_in_place(self):
        response = self.client.post(f"{self.path}/notes", {"note": "<b>hi</b>"}, headers=DATASTAR)
        self.assertEqual(response["Datastar-Mode"], "replace")
        self.assertContains(response, "&lt;b&gt;hi&lt;/b&gt;")
        self.assertContains(response, 'id="flash"')
        self.assertNotContains(response, "<html")
        self.assertEqual(self.planting.notes.get().created_by, self.user)
        response = self.client.post(f"{self.path}/notes", {"note": " "}, headers=DATASTAR)
        self.assertContains(response, "This field is required")

    def test_add_note_without_datastar(self):
        response = self.client.post(f"{self.path}/notes", {"note": "hi"})
        self.assertRedirects(response, f"{self.path}#notes")
        response = self.client.post(f"{self.path}/notes", {"note": ""})
        self.assertContains(response, "This field is required")

    def test_delete_note(self):
        note = self.planting.notes.create(note="old news")
        response = self.client.post(f"/notes/{note.pk}/delete", headers=DATASTAR)
        self.assertNotContains(response, "old news")
        note.refresh_from_db()
        self.assertTrue(note.ignore)


class MaintenanceTests(AppTestCase):
    FORM = {
        "maintenance_date": "2016-01-01",
        "status_code": "B",
        "reason_codes": ["a", "k"],
        "diameter_breast_height": "2",
    }

    def test_visit_records_note_and_stakes(self):
        path = f"/plantings/{self.planting.pk}/maintenance_records/new"
        self.assertEqual(self.client.get(path).status_code, 200)
        data = self.FORM | {"mark_stakes_removed": "on", "planting_note": "watered"}
        self.assertRedirects(self.client.post(path, data), f"/plantings/{self.planting.pk}")
        self.planting.refresh_from_db()
        self.assertTrue(self.planting.stakes_removed)
        self.assertEqual(self.planting.last_status_code, "B")
        self.assertEqual(self.planting.notes.get().note, "watered")
        self.assertEqual(self.planting.maintenance_records.get().reason_codes, "a,k")

    def test_edit_leaves_stakes_alone(self):
        Planting.objects.filter(pk=self.planting.pk).update(stakes_removed=True)
        record = self.make_maintenance(reason_codes="a,b")
        path = f"/maintenance_records/{record.pk}"
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertContains(self.client.get(f"{path}/edit"), "checked", 2)
        self.client.post(f"{path}/edit", self.FORM | {"reason_codes": []})
        record.refresh_from_db()
        self.planting.refresh_from_db()
        self.assertEqual(record.reason_codes, "")
        self.assertTrue(self.planting.stakes_removed)

    def test_delete(self):
        record = self.make_maintenance()
        response = self.client.post(f"/maintenance_records/{record.pk}/delete", headers=DATASTAR)
        self.assertContains(response, "( 0 total )")
        self.assertEqual(self.client.get(f"/maintenance_records/{record.pk}").status_code, 404)


class PermissionTests(AppTestCase):
    def test_changes_need_post(self):
        for path in (
            f"/plantings/{self.planting.pk}/delete",
            f"/trees/{self.tree.pk}/delete",
            f"/users/{self.user.pk}/delete",
        ):
            self.assertEqual(self.client.get(path).status_code, 405, path)
        self.assertEqual(User.objects.count(), 1)
