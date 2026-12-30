import json
from io import BytesIO
from smtplib import (
    SMTPAuthenticationError,
    SMTPDataError,
    SMTPRecipientsRefused,
    SMTPServerDisconnected,
)
from unittest import mock

from django.core import mail
from django.test import override_settings

from .base import DATASTAR, AppTestCase


@override_settings(
    EMAIL_HOST="smtp.example.com",
    EMAIL_HOST_USER="mail-user",
    EMAIL_HOST_PASSWORD="mail-secret",
    GOOGLE_GEOCODE_KEY="geocode-secret",
    GOOGLE_MAPS_API_KEY="maps-key",
)
class SystemTests(AppTestCase):
    def test_opening_the_page_runs_nothing(self):
        with mock.patch("tracker.geocoding.urlopen") as urlopen:
            response = self.client.get("/system")
        self.assertContains(response, "Send test email")
        self.assertContains(response, 'data-key="maps-key"')
        for secret in ("geocode-secret", "mail-secret", "mail-user"):
            self.assertNotContains(response, secret)
        urlopen.assert_not_called()
        self.assertEqual(mail.outbox, [])

    def test_needs_sign_in_and_post(self):
        self.assertEqual(self.client.get("/system/email").status_code, 405)
        self.assertEqual(self.client.post("/system/other").status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get("/system").status_code, 302)
        self.assertEqual(self.client.post("/system/email").status_code, 302)
        self.assertEqual(mail.outbox, [])

    def test_email_goes_to_the_signed_in_person_once_a_minute(self):
        response = self.client.post("/system/email", {"to": "other@example.com"}, headers=DATASTAR)
        self.assertContains(response, "Passed")
        self.assertNotContains(response, "<html")
        self.assertEqual([m.to for m in mail.outbox], [["ana@example.com"]])
        response = self.client.post("/system/email")
        self.assertContains(response, "before sending another")
        self.assertNotContains(response, "Failed")
        self.assertEqual(len(mail.outbox), 1)

    def test_email_errors_are_explained(self):
        errors = {
            SMTPAuthenticationError(535, b"no"): "refused the sign-in",
            SMTPServerDisconnected("closed"): "closed the connection",
            SMTPDataError(550, b"domain <b>unverified"): "550 domain &lt;b&gt;unverified",
            SMTPRecipientsRefused({"ana@example.com": (551, b"not local")}): "551 not local",
            TimeoutError(): "Could not connect to smtp.example.com (TimeoutError)",
        }
        for error, expected in errors.items():
            with (
                self.subTest(expected),
                mock.patch("tracker.views.system.SECONDS_BETWEEN_EMAILS", 0),
                mock.patch("tracker.views.system.send_mail", side_effect=error),
                self.assertLogs("tracker.views.system", "ERROR"),
            ):
                response = self.client.post("/system/email")
                self.assertContains(response, "Failed")
                self.assertContains(response, expected)

    @mock.patch("tracker.geocoding.urlopen")
    def test_address_lookup(self, urlopen):
        def answer(**data):
            urlopen.return_value.__enter__.return_value = BytesIO(json.dumps(data).encode())
            return self.client.post("/system/geocoding", headers=DATASTAR)

        found = [{"geometry": {"location": {"lat": 37.5, "lng": -122.5}}}]
        self.assertContains(answer(status="OK", results=found), "37.500000, -122.500000")
        response = answer(status="REQUEST_DENIED", error_message="The key is invalid.")
        self.assertContains(response, "REQUEST_DENIED: The key is invalid.")
        urlopen.side_effect = TimeoutError
        response = self.client.post("/system/geocoding")
        self.assertContains(response, "Could not get an answer from Google (TimeoutError)")
        self.assertNotContains(response, "geocode-secret")

    @override_settings(EMAIL_HOST_PASSWORD="", GOOGLE_GEOCODE_KEY="", GOOGLE_MAPS_API_KEY="")
    def test_missing_settings_are_named(self):
        response = self.client.get("/system")
        for name in ("SMTP_PASSWORD", "GOOGLE_GEOCODE_KEY", "GOOGLE_MAPS_API_KEY"):
            self.assertContains(response, f"Missing settings: {name}")
        self.client.post("/system/email")
        self.assertEqual(mail.outbox, [])
