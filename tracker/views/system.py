"""The System page: small live tests of email, Google Maps and the off-site backups."""

import logging
import time
from datetime import timedelta
from smtplib import (
    SMTPAuthenticationError,
    SMTPException,
    SMTPRecipientsRefused,
    SMTPResponseException,
    SMTPServerDisconnected,
)
from urllib.error import HTTPError
from xml.etree.ElementTree import ParseError

from django.conf import settings
from django.core.mail import send_mail
from django.http import Http404
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from .. import backups, geocoding
from ..templatetags.tracker import show
from .common import is_datastar

logger = logging.getLogger(__name__)

SECONDS_BETWEEN_EMAILS = 60
BACKUP_MAX_AGE = timedelta(hours=36)
# Richmond City Hall
ADDRESS = "450 Civic Center Plaza, Richmond, CA 94804"


def missing(**values):
    """The names of the settings that have no value."""
    return [name for name, value in values.items() if not value]


def missing_settings():
    return {
        "email": missing(
            SMTP_HOST=settings.EMAIL_HOST,
            SMTP_USERNAME=settings.EMAIL_HOST_USER,
            SMTP_PASSWORD=settings.EMAIL_HOST_PASSWORD,
        ),
        "geocoding": missing(GOOGLE_GEOCODE_KEY=settings.GOOGLE_GEOCODE_KEY),
        "backups": missing(
            BACKUP_PUBLIC_KEY=settings.BACKUP_PUBLIC_KEY,
            BACKUP_BUCKET=settings.BACKUP_BUCKET,
            BACKUP_ACCESS_KEY=settings.BACKUP_ACCESS_KEY,
            BACKUP_SECRET_KEY=settings.BACKUP_SECRET_KEY,
        ),
        "map": missing(GOOGLE_MAPS_API_KEY=settings.GOOGLE_MAPS_API_KEY),
    }


def explain_email_error(error):
    host = settings.EMAIL_HOST
    if isinstance(error, SMTPAuthenticationError):
        return f"{host} refused the sign-in. Check SMTP_USERNAME and SMTP_PASSWORD."
    if isinstance(error, SMTPServerDisconnected):
        return (
            f"{host} closed the connection. It usually does this when SMTP_USERNAME or "
            "SMTP_PASSWORD is wrong, or when the mail account or its domain is not active."
        )
    if isinstance(error, SMTPRecipientsRefused):
        error = SMTPResponseException(*next(iter(error.recipients.values())))
    if isinstance(error, SMTPResponseException):
        reply = error.smtp_error
        if isinstance(reply, bytes):
            reply = reply.decode(errors="replace")
        return f"{host} refused the message: {error.smtp_code} {reply}"
    return f"Could not connect to {host} ({type(error).__name__}). Check SMTP_HOST and SMTP_PORT."


# Each check returns whether it passed, or None if it did not run, and what to tell the person.


def check_email(request):
    """Only ever writes to the person who asks, so it can't be used to send mail to others."""
    address = request.user.email
    if not address:
        return None, "Your account has no email address. Add one on your user page first."
    wait = SECONDS_BETWEEN_EMAILS - (time.time() - request.session.get("test_email_at", 0))
    if wait > 0:
        return None, f"Wait {int(wait) + 1} seconds before sending another test email."
    request.session["test_email_at"] = time.time()
    try:
        send_mail(
            "Richmond Trees - Test Email",
            "This is a test from the System page of the Richmond Trees admin app.\n"
            "Email from the app is working.\n",
            None,
            [address],
        )
    except (SMTPException, OSError) as error:
        logger.exception("The test email could not be sent")
        return False, explain_email_error(error)
    return True, (
        f"{settings.EMAIL_HOST} accepted the message. "
        f"Check that it arrives at {address}, and look in the spam folder too."
    )


def check_geocoding(request):
    location, problem = geocoding.look_up(ADDRESS)
    if location:
        return True, f"Google found the address at {location[0]}, {location[1]}."
    return False, problem


def check_backups(request):
    try:
        backups.public_key()
        newest = backups.newest_backup()
    except backups.BackupError as error:
        return False, str(error)
    except HTTPError as error:
        logger.warning("The backup storage answered %s", error.code)
        return False, (
            f"The backup storage refused the request ({error.code}). Check BACKUP_BUCKET, "
            "BACKUP_ACCESS_KEY and BACKUP_SECRET_KEY."
        )
    except (OSError, ParseError) as error:
        logger.warning("The backup storage could not be read: %s", type(error).__name__)
        return False, f"Could not read the backup storage ({type(error).__name__})."
    if not newest:
        return False, "There are no backups yet."
    name, stored_at, size = newest
    text = f"The newest backup is from {show(stored_at)} ({max(1, round(size / 1024)):,} KB)."
    if timezone.now() - stored_at > BACKUP_MAX_AGE:
        return False, f"{text} There should be one every night, so check the nightly job."
    return True, text


CHECKS = {"email": check_email, "geocoding": check_geocoding, "backups": check_backups}


@require_safe
def system(request):
    return render(request, "system/page.html", page_context())


def page_context():
    return {
        "missing": missing_settings(),
        "address": ADDRESS,
        "api_key": settings.GOOGLE_MAPS_API_KEY,
    }


@require_POST
def system_check(request, name):
    if name not in CHECKS:
        raise Http404
    context = page_context()
    if context["missing"][name]:
        passed, text = None, "Add the missing settings first."
    else:
        passed, text = CHECKS[name](request)
    context[f"{name}_result"] = {"passed": passed, "text": text, "at": timezone.now()}
    template = f"_{name}.html" if is_datastar(request) else "page.html"
    return render(request, f"system/{template}", context)
