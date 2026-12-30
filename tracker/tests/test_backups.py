from datetime import timedelta
from io import StringIO
from subprocess import CompletedProcess
from unittest import mock
from urllib.error import HTTPError

import pyrage
from django.core import mail
from django.core.management import CommandError, call_command
from django.test import override_settings
from django.utils import timezone

from .. import backups
from .base import DATASTAR, AppTestCase

OWNER = pyrage.x25519.Identity.generate()
CONTENTS = "\n".join(
    f"1; 0 1 TABLE DATA public {model._meta.db_table} owner" for model in backups.MODELS
)
LISTING = """<ListBucketResult xmlns="http://doc.s3.amazonaws.com/2006-03-01">{items}{token}
</ListBucketResult>"""
ITEM = "<Contents><Key>{0}</Key><LastModified>{1}</LastModified><Size>{2}</Size></Contents>"


def listing(*items, token=""):
    token = token and f"<NextContinuationToken>{token}</NextContinuationToken>"
    return LISTING.format(items="".join(ITEM.format(*i) for i in items), token=token).encode()


@override_settings(
    BACKUP_PUBLIC_KEY=str(OWNER.to_public()),
    BACKUP_BUCKET="bucket",
    BACKUP_ACCESS_KEY="access",
    BACKUP_SECRET_KEY="backup-secret",
    BACKUP_ALERT_EMAIL="owner@example.com",
)
class BackupTests(AppTestCase):
    def back_up(self, contents=CONTENTS, returncode=0, lost_bytes=0):
        """Run the command with stand-ins for pg_dump, pg_restore and the storage."""

        def run(command, **options):
            output = b"the dump" if command[0] == "pg_dump" else contents.encode()
            return CompletedProcess(command, returncode, output, b"no such server")

        self.sent = None

        def send(method, name="", query=None, body=b""):
            if method == "PUT":
                self.sent = (name, body)
                return b""
            name, body = self.sent
            return listing((name, "2026-12-31T10:00:00.000Z", len(body) - lost_bytes))

        with (
            mock.patch("tracker.backups.subprocess.run", side_effect=run),
            mock.patch("tracker.backups.send", side_effect=send),
        ):
            call_command("backup", stdout=StringIO())

    def test_only_the_owner_can_read_what_is_stored(self):
        self.back_up()
        name, body = self.sent
        self.assertRegex(name, r"^database/richmond-trees-[\dTZ-]+\.dump\.age$")
        self.assertNotIn(b"the dump", body)
        self.assertEqual(pyrage.decrypt(body, [OWNER]), b"the dump")
        with self.assertRaises(pyrage.DecryptError):
            pyrage.decrypt(body, [pyrage.x25519.Identity.generate()])
        self.assertEqual(mail.outbox, [])

    def test_failures_send_an_alert(self):
        failures = [
            ({"returncode": 1}, "pg_dump failed: no such server"),
            ({"contents": CONTENTS.replace("public notes ", "")}, "no data for the table notes"),
            ({"lost_bytes": 5}, "did not keep all"),
        ]
        for options, reason in failures:
            mail.outbox.clear()
            with (
                self.subTest(reason),
                self.assertLogs("tracker.management.commands.backup", "ERROR"),
                self.assertRaises(CommandError),
            ):
                self.back_up(**options)
            self.assertEqual(self.sent is None, "lost_bytes" not in options)
            self.assertEqual(mail.outbox[0].to, ["owner@example.com"])
            self.assertIn(reason, mail.outbox[0].body)

    @override_settings(BACKUP_PUBLIC_KEY="age1pq1notusable")
    def test_an_unusable_key_is_explained(self):
        with (
            self.assertLogs("tracker.management.commands.backup", "ERROR"),
            self.assertRaises(CommandError),
        ):
            self.back_up()
        self.assertIsNone(self.sent)
        self.assertContains(self.check(return_value=listing()), "BACKUP_PUBLIC_KEY can")

    def check(self, **send):
        with mock.patch("tracker.backups.send", **send):
            return self.client.post("/system/backups", headers=DATASTAR)

    def test_system_page_reports_the_newest_backup(self):
        now = timezone.now()
        old = ("database/a", (now - timedelta(days=3)).isoformat(), 1024)
        new = ("database/b", (now - timedelta(hours=3)).isoformat(), 204800)
        response = self.check(side_effect=[listing(new, token="next"), listing(old)])
        self.assertContains(response, "Passed")
        self.assertContains(response, "(200 KB)")
        self.assertContains(self.check(return_value=listing(old)), "check the nightly job")
        self.assertContains(self.check(return_value=listing()), "There are no backups yet")
        response = self.check(side_effect=HTTPError("url", 403, "Forbidden", {}, None))
        self.assertContains(response, "refused the request (403)")
        self.assertNotContains(response, "backup-secret")
        self.assertContains(self.check(side_effect=TimeoutError), "TimeoutError")
