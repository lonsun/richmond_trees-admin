import re
from datetime import timedelta
from smtplib import SMTPException
from unittest import mock

from django.core import mail
from django.test import SimpleTestCase
from django.utils import timezone

from .. import authlogic
from ..auth import FAILED_LOGIN_LIMIT
from ..models import User
from .base import DATASTAR, AppTestCase

# Made by the Rails app's own scrypt gem from "benrocks1" + "saltcolumn".
RAILS_HASH = (
    "400$8$10$3c77975948689955$cf0190beabce0da8ecb65579e07d0ad46a041b5f1223813d6db43f27544df559"
)
RAILS_HASH_ZERO_SALT = (
    "400$8$10$00007948689955aa$ea7fa5e269559301976e30110709493d68da1cb009f6cc79928640d7fb240cd2"
)


class AuthlogicTests(SimpleTestCase):
    def test_verifies_hashes_from_rails(self):
        for encoded in (RAILS_HASH, RAILS_HASH_ZERO_SALT):
            self.assertTrue(authlogic.is_authlogic_hash(encoded))
            self.assertTrue(authlogic.verify("benrocks1", encoded, "saltcolumn"))
            self.assertFalse(authlogic.verify("benrocks2", encoded, "saltcolumn"))
            self.assertFalse(authlogic.verify("benrocks1", encoded, "other"))

    def test_leaves_django_hashes_alone(self):
        self.assertFalse(authlogic.is_authlogic_hash("pbkdf2_sha256$1000000$abc$def="))
        self.assertFalse(authlogic.is_authlogic_hash("!unusable"))


class LoginTests(AppTestCase):
    def setUp(self):
        pass  # signed out

    def login(self, username="ana", password="benrocks1", **extra):
        return self.client.post("/", {"username": username, "password": password, **extra})

    def test_pages_need_login(self):
        response = self.client.get("/plantings", follow=True)
        self.assertRedirects(response, "/?next=/plantings")
        self.assertContains(response, "You must be logged in")

    def test_login_ignores_case_and_records_the_visit(self):
        for _ in range(2):
            self.assertRedirects(self.login("ANA"), "/home")
            self.client.post("/logout")
        self.user.refresh_from_db()
        self.assertEqual(self.user.login_count, 2)
        self.assertLess(self.user.last_login_at, self.user.current_login_at)
        self.assertEqual(self.user.last_login_ip, "127.0.0.1")

    def test_login_returns_to_the_requested_page(self):
        self.assertRedirects(self.login(next="/trees"), "/trees")

    def test_rails_password_works_and_is_upgraded(self):
        User.objects.filter(pk=self.user.pk).update(password=RAILS_HASH, password_salt="saltcolumn")
        self.assertEqual(self.login(password="wrong").status_code, 200)
        self.assertRedirects(self.login(), "/home")
        self.user.refresh_from_db()
        self.assertFalse(authlogic.is_authlogic_hash(self.user.password))
        self.client.post("/logout")
        self.assertRedirects(self.login(), "/home")

    def test_inactive_user_cannot_log_in(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertContains(self.login(), "not active")

    def test_deactivating_ends_the_session(self):
        self.client.force_login(self.user)
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertRedirects(self.client.get("/home"), "/?next=/home")

    def test_lockout_after_too_many_failures(self):
        User.objects.filter(pk=self.user.pk).update(failed_login_count=FAILED_LOGIN_LIMIT - 1)
        self.login(password="wrong")
        self.assertEqual(self.login().status_code, 200)
        User.objects.filter(pk=self.user.pk).update(updated_at=timezone.now() - timedelta(hours=3))
        self.assertRedirects(self.login(), "/home")
        self.user.refresh_from_db()
        self.assertEqual(self.user.failed_login_count, 0)


class PasswordLinkTests(AppTestCase):
    def setUp(self):
        pass  # signed out

    def link(self):
        return re.search(r"http://testserver(\S+)", mail.outbox[-1].body).group(1)

    def choose_password(self, link, password="correct-horse-9", confirm=None):
        form = self.client.get(link, follow=True)
        path = form.redirect_chain[-1][0] if form.redirect_chain else link
        return self.client.post(
            path, {"new_password1": password, "new_password2": confirm or password}
        )

    def test_reset_by_username_or_email(self):
        for name in ("ANA", "ana@example.com"):
            self.assertRedirects(self.client.post("/password_resets/new", {"username": name}), "/")
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[0].subject, "Richmond Trees - Password Reset Instructions")
        self.assertRedirects(self.choose_password(self.link()), "/home")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("correct-horse-9"))

    def test_link_works_once(self):
        self.client.post("/password_resets/new", {"username": "ana"})
        self.choose_password(self.link())
        self.assertContains(self.client.get(self.link()), "no longer works")

    def test_mismatch_changes_nothing(self):
        self.client.post("/password_resets/new", {"username": "ana"})
        response = self.choose_password(self.link(), confirm="something-else-9")
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("benrocks1"))

    def test_unknown_name_gives_the_same_answer(self):
        responses = [
            self.client.post("/password_resets/new", {"username": name}, follow=True)
            for name in ("ana", "nobody")
        ]
        for response in responses:
            self.assertContains(response, "If an active account matches")
        self.assertEqual(len(mail.outbox), 1)

    def test_deactivated_user_cannot_let_themselves_back_in(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.client.post("/password_resets/new", {"username": "ana"})
        self.assertEqual(mail.outbox, [])


class UserTests(AppTestCase):
    NEW = {"first_name": "New", "last_name": "User", "username": "new", "email": "n@example.com"}

    def test_new_user_activates_by_email(self):
        response = self.client.post("/users/new", self.NEW)
        user = User.objects.get(username="new")
        self.assertRedirects(response, f"/users/{user.pk}")
        self.assertEqual(mail.outbox[0].subject, "Richmond Trees - Activate Your Account")
        self.assertFalse(user.is_active)
        self.client.logout()
        link = re.search(r"http://testserver(\S+)", mail.outbox[0].body).group(1)
        path = self.client.get(link).url
        password = {"new_password1": "correct-horse-9", "new_password2": "correct-horse-9"}
        self.assertRedirects(self.client.post(path, password), "/home")
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_user_is_kept_when_email_fails(self):
        with mock.patch("tracker.views.accounts.send_mail", side_effect=SMTPException):
            response = self.client.post("/users/new", self.NEW, follow=True)
        self.assertContains(response, "could not be sent")
        self.assertTrue(User.objects.filter(username="new").exists())

    def test_username_and_email_must_be_unique(self):
        data = self.NEW | {"username": "ANA", "email": "ANA@example.com"}
        response = self.client.post("/users/new", data)
        self.assertContains(response, "Another user already has this username.")
        self.assertContains(response, "Another user already has this email.")

    def test_only_own_password_can_be_edited(self):
        other = User.objects.create(is_active=True, password="!", **self.NEW)
        data = {"is_active": "on", "password1": "correct-horse-9", "password2": "correct-horse-9"}
        self.client.post(f"/users/{other.pk}/edit", self.NEW | data)
        other.refresh_from_db()
        self.assertEqual(other.password, "!")
        mine = {"first_name": "A", "last_name": "L", "username": "ana", "email": "a@example.com"}
        response = self.client.post(f"/users/{self.user.pk}/edit", mine | data)
        self.assertRedirects(response, f"/users/{self.user.pk}")  # still signed in
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("correct-horse-9"))

    def test_admin_can_send_a_link_to_an_inactive_user(self):
        other = User.objects.create(is_active=False, password="!", **self.NEW)
        self.client.post(f"/users/{other.pk}/password_reset")
        self.assertEqual(mail.outbox[0].to, ["n@example.com"])

    def test_delete(self):
        response = self.client.post(f"/users/{self.user.pk}/delete", follow=True)
        self.assertContains(response, "User cannot be deleted")
        other = User.objects.create(password="!", **self.NEW)
        self.client.post(f"/users/{other.pk}/delete")
        self.assertFalse(User.objects.filter(pk=other.pk).exists())

    def test_pages_load(self):
        for path in ("/users", "/users/new", f"/users/{self.user.pk}", "/home"):
            self.assertEqual(self.client.get(path).status_code, 200, path)

    def test_expired_session_during_a_datastar_request(self):
        self.client.logout()
        response = self.client.get("/adoption_requests", headers=DATASTAR)
        self.assertRedirects(response, "/")
