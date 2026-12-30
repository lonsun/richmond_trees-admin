from django.contrib import messages
from django.db import transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST, require_safe

from .. import exports, geocoding
from ..forms import (
    AdoptionRequestForm,
    MaintenanceRecordForm,
    NewMaintenanceRecordForm,
    NoteForm,
    PlantingForm,
    TreeForm,
    ZoneForm,
)
from ..models import AdoptionRequest, MaintenanceRecord, Note, Planting, Tree, Zone
from ..records import with_details
from .common import back_to_listing, is_datastar, posted, remember_listing


@require_safe
def home(request):
    """The home page, and its search for a planting by ID."""
    planting_id = request.GET.get("planting_id", "").strip()
    if planting_id:
        if planting_id.isdecimal():
            planting = Planting.objects.active().filter(pk=int(planting_id)).first()
            if planting:
                return redirect("planting_detail", planting.pk)
        messages.error(request, f"There is no planting with the ID \u201c{planting_id}\u201d.")
    return render(request, "home.html")


def save_new_or_existing(form, user):
    if not form.instance.pk:
        form.instance.created_by = user
    return form.save()


def edit_simple(request, model, form_class, pk, titles):
    """Add or edit a tree or a zone."""
    instance = get_object_or_404(model, pk=pk) if pk else None
    form = form_class(posted(request), instance=instance)
    name = model._meta.verbose_name
    if form.is_valid():
        saved = save_new_or_existing(form, request.user)
        verb = "updated" if pk else "created"
        messages.success(request, f"{name.capitalize()} was successfully {verb}.")
        return redirect(f"{name}_detail", saved.pk)
    return render(request, "form.html", {"form": form, "title": titles[bool(pk)]})


def delete_simple(request, model, pk, in_use):
    """Delete a tree or a zone, unless other records refer to it."""
    instance = get_object_or_404(model, pk=pk)
    name = model._meta.verbose_name
    try:
        instance.delete()
    except ProtectedError:
        messages.error(request, in_use)
        return redirect(f"{name}_list")
    messages.success(request, f"{name.capitalize()} was deleted.")
    return back_to_listing(request, f"{name}_list")


# Trees


@require_safe
def tree_list(request):
    remember_listing(request)
    trees = Tree.objects.order_by("common_name", "id")
    return render(request, "trees/list.html", {"trees": trees})


@require_safe
def tree_detail(request, pk):
    return render(request, "trees/detail.html", {"object": get_object_or_404(Tree, pk=pk)})


def tree_edit(request, pk=None):
    return edit_simple(request, Tree, TreeForm, pk, ["Add a New Tree", "Edit Tree"])


@require_POST
def tree_delete(request, pk):
    in_use = "Tree cannot be deleted because a planting or adoption request uses it."
    return delete_simple(request, Tree, pk, in_use)


# Zones


@require_safe
def zone_list(request):
    remember_listing(request)
    return render(request, "zones/list.html", {"zones": Zone.objects.order_by("id")})


@require_safe
def zone_csv(request):
    return exports.zones(Zone.objects.order_by("id"))


@require_safe
def zone_detail(request, pk):
    return render(request, "zones/detail.html", {"object": get_object_or_404(Zone, pk=pk)})


def zone_edit(request, pk=None):
    return edit_simple(request, Zone, ZoneForm, pk, ["Add a New Zone", "Edit Zone"])


@require_POST
def zone_delete(request, pk):
    in_use = "Zone cannot be deleted because an adoption request uses it."
    return delete_simple(request, Zone, pk, in_use)


# Adoption requests


@require_safe
def adoption_request_list(request):
    remember_listing(request)
    include_completed = request.GET.get("include_completed") == "on"
    adoption_requests = AdoptionRequest.objects.active().select_related("tree").order_by("id")
    if not include_completed:
        adoption_requests = adoption_requests.filter(completed=False)
    template = "_listing.html" if is_datastar(request) else "list.html"
    return render(
        request,
        f"adoption_requests/{template}",
        {"adoption_requests": adoption_requests, "include_completed": include_completed},
    )


@require_safe
def adoption_request_detail(request, pk):
    adoption_request = get_object_or_404(
        AdoptionRequest.objects.active().select_related("zone", "tree", "created_by"), pk=pk
    )
    return render(request, "adoption_requests/detail.html", {"object": adoption_request})


def adoption_request_edit(request, pk=None):
    instance = get_object_or_404(AdoptionRequest.objects.active(), pk=pk) if pk else None
    form = AdoptionRequestForm(posted(request), instance=instance)
    if form.is_valid():
        if form.needs_location:
            location = geocoding.geocode(form.instance.full_address)
            if location:
                form.instance.latitude, form.instance.longitude = location
            else:
                messages.warning(
                    request,
                    "The address could not be found on the map. "
                    + (
                        "Check it, and save it again to retry."
                        if form.instance.latitude is None
                        else "The map still shows the location of the old address."
                    ),
                )
        saved = save_new_or_existing(form, request.user)
        verb = "updated" if pk else "created"
        messages.success(request, f"Adoption request was successfully {verb}.")
        return redirect("adoption_request_detail", saved.pk)
    title = "Edit Adoption Request" if pk else "Add an Adoption Request"
    return render(request, "form.html", {"form": form, "title": title})


@require_POST
def adoption_request_delete(request, pk):
    get_object_or_404(AdoptionRequest.objects.active(), pk=pk).soft_delete()
    messages.success(request, "Adoption request was deleted.")
    return back_to_listing(request, "adoption_request_list")


# Plantings


def ordered_plantings():
    return with_details(Planting.objects.active()).order_by(
        "adoption_request__street_name", "adoption_request__house_number", "id"
    )


@require_safe
def planting_list(request):
    remember_listing(request)
    return render(request, "plantings/list.html", {"plantings": ordered_plantings()})


@require_safe
def planting_csv(request):
    return exports.plantings(ordered_plantings())


def planting_context(planting, note_form=None):
    return {
        "object": planting,
        "maintenance_records": planting.maintenance_records.active()
        .select_related("created_by")
        .order_by("-maintenance_date", "-id"),
        "notes": planting.notes.active()
        .select_related("created_by")
        .order_by("-created_at", "-id"),
        "note_form": note_form or NoteForm(),
    }


@require_safe
def planting_detail(request, pk):
    planting = get_object_or_404(
        Planting.objects.active().select_related("adoption_request__zone", "tree"), pk=pk
    )
    return render(request, "plantings/detail.html", planting_context(planting))


def planting_edit(request, pk=None):
    instance = get_object_or_404(Planting.objects.active(), pk=pk) if pk else None
    form = PlantingForm(posted(request), instance=instance)
    if form.is_valid():
        saved = save_new_or_existing(form, request.user)
        verb = "updated" if pk else "created"
        messages.success(request, f"Planting was successfully {verb}.")
        return redirect("planting_detail", saved.pk)
    title = "Edit Planting" if pk else "Add a Planting"
    return render(request, "form.html", {"form": form, "title": title})


@require_POST
def planting_delete(request, pk):
    get_object_or_404(Planting.objects.active(), pk=pk).soft_delete()
    messages.success(request, "Planting was deleted.")
    return back_to_listing(request, "planting_list")


# Notes and maintenance records, shown on their planting's page


def planting_section(request, planting, section, note_form=None):
    """Datastar swaps in the changed section; without Datastar, reload the page."""
    if is_datastar(request):
        context = planting_context(planting, note_form)
        response = render(request, f"plantings/_{section}_patch.html", context)
        # The default is to merge into the page, which would keep the text already typed.
        response["Datastar-Mode"] = "replace"
        return response
    if note_form and note_form.errors:
        return render(request, "plantings/detail.html", planting_context(planting, note_form))
    return redirect(reverse("planting_detail", args=[planting.pk]) + f"#{section}")


@require_POST
def note_add(request, pk):
    planting = get_object_or_404(Planting.objects.active(), pk=pk)
    form = NoteForm(request.POST, instance=Note(planting=planting, created_by=request.user))
    if not form.is_valid():
        return planting_section(request, planting, "notes", form)
    form.save()
    messages.success(request, "Note was successfully created.")
    return planting_section(request, planting, "notes")


@require_POST
def note_delete(request, pk):
    note = get_object_or_404(Note.objects.active(), pk=pk)
    note.soft_delete()
    messages.success(request, "Note was deleted.")
    return planting_section(request, note.planting, "notes")


def maintenance_new(request, planting_pk):
    planting = get_object_or_404(Planting.objects.active(), pk=planting_pk)
    form = NewMaintenanceRecordForm(
        posted(request),
        instance=MaintenanceRecord(planting=planting, created_by=request.user),
        initial={"mark_stakes_removed": planting.stakes_removed},
    )
    if form.is_valid():
        with transaction.atomic():
            form.save()
            planting.stakes_removed = form.cleaned_data["mark_stakes_removed"]
            planting.save(update_fields=["stakes_removed", "updated_at"])
            if form.cleaned_data["planting_note"]:
                planting.notes.create(
                    note=form.cleaned_data["planting_note"], created_by=request.user
                )
        messages.success(request, "Maintenance record was successfully created.")
        return redirect("planting_detail", planting.pk)
    context = {"form": form, "title": "Add a Maintenance Record", "planting": planting}
    return render(request, "form.html", context)


@require_safe
def maintenance_detail(request, pk):
    record = get_object_or_404(
        MaintenanceRecord.objects.active().select_related("created_by"), pk=pk
    )
    return render(request, "maintenance_records/detail.html", {"object": record})


def maintenance_edit(request, pk):
    record = get_object_or_404(MaintenanceRecord.objects.active(), pk=pk)
    form = MaintenanceRecordForm(posted(request), instance=record)
    if form.is_valid():
        form.save()
        messages.success(request, "Maintenance record was successfully updated.")
        return redirect("planting_detail", record.planting_id)
    context = {"form": form, "title": "Edit Maintenance Record", "planting": record.planting}
    return render(request, "form.html", context)


@require_POST
def maintenance_delete(request, pk):
    record = get_object_or_404(MaintenanceRecord.objects.active(), pk=pk)
    record.soft_delete()
    messages.success(request, "Maintenance record was deleted.")
    return planting_section(request, record.planting, "maintenance")
