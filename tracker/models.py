"""Models on top of the tables the Rails app created.

Table names, column names and column types match the Rails schema, so this app can
start on a copy of the Rails database without changing any existing data.
"""

import secrets

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models, transaction
from django.utils import timezone

from . import authlogic
from .fields import RailsDateTimeField


def random_token():
    return secrets.token_hex(32)


class Timestamped(models.Model):
    created_at = RailsDateTimeField(auto_now_add=True, null=True)
    updated_at = RailsDateTimeField(auto_now=True, null=True)

    class Meta:
        abstract = True


class SoftDeleteQuerySet(models.QuerySet):
    def active(self):
        """Leave out deleted records. A NULL flag (rows older than the column) is not deleted."""
        return self.exclude(ignore=True)


class SoftDelete(models.Model):
    """Deleting only sets `ignore`; nothing in the app removes these rows."""

    ignore = models.BooleanField(null=True, default=False, editable=False)

    objects = SoftDeleteQuerySet.as_manager()

    class Meta:
        abstract = True

    def soft_delete(self):
        self.ignore = True
        self.save(update_fields=["ignore", "updated_at"])


def created_by_field():
    return models.ForeignKey(
        "tracker.User",
        models.PROTECT,
        db_column="user_id",
        null=True,
        editable=False,
        related_name="+",
    )


class UserManager(BaseUserManager):
    def get_by_natural_key(self, username):
        """Usernames are case-insensitive, preferring an exact match."""
        matches = list(self.filter(username__iexact=username).order_by("id"))
        for user in matches:
            if user.username == username:
                return user
        if matches:
            return matches[0]
        raise self.model.DoesNotExist

    def create_superuser(self, username, email, password, **names):
        """For `manage.py createsuperuser`. The app has no roles, so this is a normal user."""
        user = self.model(username=username, email=email, is_active=True, **names)
        user.set_password(password)
        user.save()
        return user


class User(AbstractBaseUser, Timestamped):
    username = models.CharField()
    email = models.CharField()
    first_name = models.CharField(null=True)
    last_name = models.CharField(null=True)
    phone = models.CharField(null=True, blank=True)
    is_active = models.BooleanField("active", db_column="active", null=True, default=False)

    # Holds a Django hash, or an Authlogic one until the person next signs in.
    password = models.CharField(db_column="crypted_password")
    password_salt = models.CharField(default="", blank=True, editable=False)

    # Sign-in tracking. These columns replace Django's own last_login.
    last_login = None
    login_count = models.IntegerField(default=0, editable=False)
    failed_login_count = models.IntegerField(null=True, editable=False)
    last_request_at = RailsDateTimeField(null=True, editable=False)
    last_login_at = RailsDateTimeField(null=True, editable=False)
    current_login_at = RailsDateTimeField(null=True, editable=False)
    last_login_ip = models.CharField(null=True, editable=False)
    current_login_ip = models.CharField(null=True, editable=False)

    # Only Rails reads these, but the columns are NOT NULL.
    persistence_token = models.CharField(default=random_token, editable=False)
    single_access_token = models.CharField(default=random_token, editable=False)
    perishable_token = models.CharField(default=random_token, editable=False)

    objects = UserManager()

    USERNAME_FIELD = "username"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["email", "first_name", "last_name"]

    class Meta:
        db_table = "users"

    def __str__(self):
        return self.full_name or self.username

    @property
    def full_name(self):
        return f"{self.first_name or ''} {self.last_name or ''}".strip()

    def check_password(self, raw_password):
        if not authlogic.is_authlogic_hash(self.password):
            return super().check_password(raw_password)
        if not authlogic.verify(raw_password, self.password, self.password_salt):
            return False
        self.set_password(raw_password)
        self.password_salt = ""
        self.save(update_fields=["password", "password_salt"])
        return True

    def record_login(self, ip):
        self.login_count += 1
        self.failed_login_count = 0
        self.last_login_at, self.current_login_at = self.current_login_at, timezone.now()
        self.last_login_ip, self.current_login_ip = self.current_login_ip, ip
        self.save(
            update_fields=[
                "login_count",
                "failed_login_count",
                "last_login_at",
                "current_login_at",
                "last_login_ip",
                "current_login_ip",
            ]
        )


class Tree(Timestamped):
    """A tree species."""

    common_name = models.CharField(null=True)
    scientific_name = models.CharField(null=True, blank=True)
    family_name = models.CharField(null=True, blank=True)
    created_by = created_by_field()

    class Meta:
        db_table = "trees"

    def __str__(self):
        return self.common_name or ""


class Zone(Timestamped):
    name = models.CharField(null=True, blank=True)
    description = models.CharField(null=True, blank=True)
    created_by = created_by_field()

    class Meta:
        db_table = "zones"

    def __str__(self):
        return self.name or ""


class AdoptionRequest(SoftDelete, Timestamped):
    DEFAULT_CITY = "Richmond"
    DEFAULT_STATE = "CA"
    ADDRESS_FIELDS = {"house_number", "street_name", "city", "state", "zip_code"}

    received_on = models.DateField(null=True)
    house_number = models.IntegerField(null=True)
    street_name = models.CharField(null=True)
    city = models.CharField(null=True, blank=True)
    state = models.CharField(null=True, blank=True)
    zip_code = models.CharField(null=True, blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=6, null=True, editable=False)
    longitude = models.DecimalField(max_digits=10, decimal_places=6, null=True, editable=False)
    zone = models.ForeignKey(Zone, models.PROTECT, null=True, blank=True)

    owner_first_name = models.CharField(null=True, blank=True)
    owner_last_name = models.CharField(null=True, blank=True)
    owner_email = models.CharField(null=True, blank=True)
    owner_phone = models.CharField(null=True, blank=True)
    spanish_speaker = models.BooleanField(null=True)
    source = models.CharField(null=True, blank=True)

    concrete_removal = models.BooleanField(null=True)
    wires = models.BooleanField(null=True)
    room_for_tree = models.BooleanField(null=True)
    plant_space_width = models.CharField(null=True, blank=True)
    tree = models.ForeignKey(
        Tree, models.PROTECT, null=True, blank=True, verbose_name="tree preference"
    )
    number_of_trees = models.IntegerField(null=True, blank=True)

    contacted_on = models.DateField(null=True, blank=True)
    form_sent_to_cor_on = models.DateField("form sent to COR on", null=True, blank=True)
    site_pre_assessed_on = models.DateField("site pre-assessed (by RT) on", null=True, blank=True)
    site_assessed_on = models.DateField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    completed = models.BooleanField(null=True)
    created_by = created_by_field()

    class Meta:
        db_table = "adoption_requests"

    def __str__(self):
        return f"{self.full_address} | {self.owner_full_name}"

    @property
    def street_address(self):
        return " ".join(str(p) for p in (self.house_number, self.street_name) if p)

    @property
    def full_address(self):
        parts = (self.street_address, self.city, self.state, self.zip_code)
        return ", ".join(p for p in parts if p)

    @property
    def owner_full_name(self):
        return f"{self.owner_first_name or ''} {self.owner_last_name or ''}".strip()


class Planting(SoftDelete, Timestamped):
    adoption_request = models.ForeignKey(
        AdoptionRequest, models.PROTECT, null=True, related_name="plantings"
    )
    planted_on = models.DateField(null=True)
    event = models.CharField(null=True, blank=True)
    tree = models.ForeignKey(Tree, models.PROTECT, null=True)
    placement = models.CharField(null=True, blank=True)
    plant_space_width = models.CharField(null=True, blank=True)
    stakes_removed = models.BooleanField(null=True)
    initial_checks_received = models.BooleanField(null=True, default=False)
    created_by = created_by_field()

    # Copied from the latest maintenance record, for listings and reports.
    last_maintenance_date = models.DateField(null=True, editable=False)
    last_status_code = models.CharField(null=True, editable=False)

    class Meta:
        db_table = "plantings"

    @property
    def last_note(self):
        if hasattr(self, "active_notes"):  # set by records.with_details()
            return self.active_notes[-1] if self.active_notes else None
        return self.notes.active().order_by("id").last()

    def refresh_last_maintenance(self):
        latest = (
            self.maintenance_records.active()
            .order_by(models.F("maintenance_date").desc(nulls_last=True), "-id")
            .first()
        )
        self.last_maintenance_date = latest.maintenance_date if latest else None
        self.last_status_code = latest.status_code if latest else None
        self.save(update_fields=["last_maintenance_date", "last_status_code", "updated_at"])


class MaintenanceRecord(SoftDelete, Timestamped):
    # Tree health, from A (best) to F, like school grades.
    STATUS_CODES = {
        "A": "Very healthy",
        "B": "Good",
        "C": "Struggling",
        "D": "Almost dead",
        "F": "Dead or gone",
        "U": "Unknown",
    }
    # Why a tree has its status, mainly for the poor ones.
    REASON_CODES = {
        "a": "Needs water",
        "b": "Snapped leader",
        "c": "Suckering",
        "d": "Low vigor - reason unknown",
        "e": "Poorly planted",
        "f": "Weak trunk",
        "g": "Damaged trunk",
        "h": "Planted too deeply",
        "i": "Planted too high",
        "j": "Weeds/grass plants in basin",
        "k": "Blight/disease/insects",
        "l": "Wind damage",
        "m": "Poor drainage",
        "n": "Poor rooting",
        "p": "Poor structure",
        "q": "Root crown buried after planting",
        "r": "Leaf chlorosis",
    }

    planting = models.ForeignKey(
        Planting, models.PROTECT, null=True, editable=False, related_name="maintenance_records"
    )
    maintenance_date = models.DateField(null=True)
    status_code = models.CharField(null=True)
    reason_codes = models.CharField(null=True, blank=True)  # comma-separated, e.g. "a,b"
    diameter_breast_height = models.CharField(null=True)
    created_by = created_by_field()

    class Meta:
        db_table = "maintenance_records"

    @transaction.atomic
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.planting:
            self.planting.refresh_last_maintenance()


class Note(SoftDelete, Timestamped):
    planting = models.ForeignKey(
        Planting, models.PROTECT, null=True, editable=False, related_name="notes"
    )
    note = models.TextField(null=True)
    created_by = created_by_field()

    class Meta:
        db_table = "notes"
