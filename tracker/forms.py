import re

from django import forms
from django.contrib.auth.password_validation import (
    password_validators_help_texts,
    validate_password,
)
from django.core.validators import validate_email

from .models import AdoptionRequest, MaintenanceRecord, Note, Planting, Tree, User, Zone


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%d", **kwargs)


class BootstrapMixin:
    """Bootstrap 3 classes and the browser's own date picker."""

    template_name = "forms/stacked.html"

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field, forms.DateField):
                field.widget = DateInput(attrs=field.widget.attrs)
            if not isinstance(field.widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple)):
                field.widget.attrs["class"] = "form-control"


def checkbox(label=None):
    return forms.BooleanField(required=False, label=label)


class TreeForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Tree
        fields = ["common_name", "scientific_name", "family_name"]


class ZoneForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Zone
        fields = ["name", "description"]


class UserForm(BootstrapMixin, forms.ModelForm):
    is_active = checkbox("Active")
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ["is_active", "first_name", "last_name", "username", "email", "phone"]

    def clean_username(self):
        username = self.cleaned_data["username"]
        if username == self.instance.username:
            return username
        if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9.+\-_@ ]{2,}", username):
            raise forms.ValidationError(
                "Use at least 3 characters: letters, numbers, spaces, and . + - _ @"
            )
        return self._unique("username", username)

    def clean_email(self):
        return self._unique("email", self.cleaned_data["email"])

    def _unique(self, field, value):
        others = User.objects.exclude(pk=self.instance.pk)
        if others.filter(**{f"{field}__iexact": value}).exists():
            raise forms.ValidationError(f"Another user already has this {field}.")
        return value


class OwnUserForm(UserForm):
    """People can change their own password here, but not anyone else's."""

    password1 = forms.CharField(
        label="New password",
        required=False,
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Leave blank to keep your current password. "
        + " ".join(password_validators_help_texts()),
    )
    password2 = forms.CharField(
        label="Password confirmation",
        required=False,
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password1")
        if password != cleaned.get("password2"):
            self.add_error("password2", "The two passwords don't match.")
        elif password:
            try:
                validate_password(password, self.instance)
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return cleaned

    def save(self, commit=True):
        if self.cleaned_data["password1"]:
            self.instance.set_password(self.cleaned_data["password1"])
            self.instance.password_salt = ""
        return super().save(commit)


class AdoptionRequestForm(BootstrapMixin, forms.ModelForm):
    # Not an email input: the browser would refuse to submit a malformed saved email.
    owner_email = forms.CharField(
        required=False, empty_value=None, widget=forms.TextInput(attrs={"inputmode": "email"})
    )
    concrete_removal = checkbox()
    wires = checkbox()
    spanish_speaker = checkbox()
    room_for_tree = checkbox()
    completed = checkbox()

    class Meta:
        model = AdoptionRequest
        fields = [
            "received_on",
            "house_number",
            "street_name",
            "city",
            "state",
            "zip_code",
            "zone",
            "owner_first_name",
            "owner_last_name",
            "owner_email",
            "owner_phone",
            "concrete_removal",
            "wires",
            "spanish_speaker",
            "source",
            "contacted_on",
            "form_sent_to_cor_on",
            "site_pre_assessed_on",
            "site_assessed_on",
            "tree",
            "number_of_trees",
            "plant_space_width",
            "room_for_tree",
            "note",
            "completed",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.initial.setdefault("city", AdoptionRequest.DEFAULT_CITY)
            self.initial.setdefault("state", AdoptionRequest.DEFAULT_STATE)
        self.fields["tree"].queryset = Tree.objects.order_by("common_name")
        self.fields["zone"].queryset = Zone.objects.order_by("id")

    def clean_owner_email(self):
        """Check new emails only, so older records with a malformed one can still be saved."""
        email = self.cleaned_data["owner_email"]
        if email and "owner_email" in self.changed_data:
            validate_email(email)
        return email

    @property
    def needs_location(self):
        """The address is new or changed, or an earlier lookup didn't work."""
        return self.instance.latitude is None or bool(
            AdoptionRequest.ADDRESS_FIELDS.intersection(self.changed_data)
        )


class PlantingForm(BootstrapMixin, forms.ModelForm):
    stakes_removed = checkbox()
    initial_checks_received = checkbox()

    class Meta:
        model = Planting
        fields = [
            "adoption_request",
            "planted_on",
            "event",
            "tree",
            "placement",
            "plant_space_width",
            "stakes_removed",
            "initial_checks_received",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Keep the current adoption request selectable even if it was deleted.
        self.fields["adoption_request"].queryset = (
            AdoptionRequest.objects.active()
            | AdoptionRequest.objects.filter(pk=self.instance.adoption_request_id)
        ).order_by("house_number", "street_name")
        self.fields["tree"].queryset = Tree.objects.order_by("common_name")
        if not self.instance.pk:
            del self.fields["initial_checks_received"]


class MaintenanceRecordForm(BootstrapMixin, forms.ModelForm):
    status_code = forms.ChoiceField(
        choices=[(k, f"{k} - {v}") for k, v in MaintenanceRecord.STATUS_CODES.items()]
    )
    reason_codes = forms.MultipleChoiceField(
        required=False,
        widget=forms.CheckboxSelectMultiple,
        choices=[(k, f"{k} - {v}") for k, v in MaintenanceRecord.REASON_CODES.items()],
    )

    class Meta:
        model = MaintenanceRecord
        fields = ["maintenance_date", "status_code", "reason_codes", "diameter_breast_height"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["reason_codes"] = (self.instance.reason_codes or "").split(",")

    def clean_reason_codes(self):
        return ",".join(self.cleaned_data["reason_codes"])


class NewMaintenanceRecordForm(MaintenanceRecordForm):
    """A field visit also records a note and whether the stakes came out."""

    planting_note = forms.CharField(label="Note", required=False)
    mark_stakes_removed = checkbox("Stakes removed (on associated planting)")


class NoteForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Note
        fields = ["note"]
        widgets = {"note": forms.Textarea(attrs={"rows": 3})}


ANY_YES_NO = [("ignore", "Both"), ("yes", "Yes"), ("no", "No")]
YES_NO = [("yes", "Yes"), ("no", "No")]


class ReportForm(BootstrapMixin, forms.Form):
    template_name = "forms/horizontal.html"

    zone_ids = forms.ModelMultipleChoiceField(
        Zone.objects.order_by("id"), required=False, label="Zones"
    )
    house_number_gt = forms.IntegerField(required=False, label="House number >=")
    house_number_lt = forms.IntegerField(required=False, label="House number <=")
    street_name = forms.CharField(required=False, help_text="Use % as a wildcard, as in %barrett%.")
    zip_code = forms.CharField(required=False)


class PlantingsReportForm(ReportForm):
    planted_on_from = forms.DateField(required=False)
    planted_on_to = forms.DateField(required=False)
    owner_first_name = forms.CharField(required=False)
    owner_last_name = forms.CharField(required=False)
    tree_id = forms.ModelMultipleChoiceField(
        Tree.objects.order_by("common_name"), required=False, label="Trees"
    )
    last_maintenance_from = forms.DateField(required=False)
    last_maintenance_to = forms.DateField(required=False)
    include_nil_maintenance_records = forms.ChoiceField(
        choices=YES_NO, required=False, label="Include plantings with no maintenance records"
    )
    last_status_codes = forms.MultipleChoiceField(
        required=False,
        choices=[(k, f"{k} - {v}") for k, v in MaintenanceRecord.STATUS_CODES.items()],
        initial=[code for code in MaintenanceRecord.STATUS_CODES if code != "F"],
        widget=forms.CheckboxSelectMultiple,
    )
    note = forms.CharField(required=False, help_text="Use % as a wildcard, as in %water%.")
    stakes_removed = forms.ChoiceField(choices=ANY_YES_NO, required=False)
    initial_checks_received = forms.ChoiceField(choices=ANY_YES_NO, required=False, initial="no")

    field_order = [
        "planted_on_from",
        "planted_on_to",
        "zone_ids",
        "owner_first_name",
        "owner_last_name",
        "house_number_gt",
        "house_number_lt",
        "street_name",
        "zip_code",
    ]


class AdoptionRequestsReportForm(ReportForm):
    received_on_from = forms.DateField(required=False)
    received_on_to = forms.DateField(required=False)
    completed = forms.ChoiceField(choices=ANY_YES_NO, required=False, initial="no")
    include_nil_received_on = forms.ChoiceField(
        choices=YES_NO,
        required=False,
        label="Include entries with no received on date (legacy)",
    )

    field_order = ["received_on_from", "received_on_to"]
