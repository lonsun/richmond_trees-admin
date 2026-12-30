import logging

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError

from tracker import backups

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Store an encrypted copy of the database off-site. Runs every night."

    def handle(self, **options):
        try:
            name = backups.back_up()
        except Exception as error:
            logger.exception("The off-site backup failed")
            self.alert(error)
            raise CommandError("The off-site backup failed.") from error
        self.stdout.write(f"Stored {name}")

    def alert(self, error):
        if not settings.BACKUP_ALERT_EMAIL:
            return
        send_mail(
            "Richmond Trees - Backup Failed",
            f"Tonight's encrypted off-site backup failed:\n\n{type(error).__name__}: {error}\n\n"
            "The System page in the admin app shows the newest backup that worked.\n",
            None,
            [settings.BACKUP_ALERT_EMAIL],
            fail_silently=True,
        )
