from django.urls import path

from .views import accounts, records, reports, system

urlpatterns = [
    # Signing in
    path("", accounts.Login.as_view(), name="login"),
    path("login", accounts.Login.as_view()),
    path("logout", accounts.Logout.as_view(), name="logout"),
    path("password_resets/new", accounts.request_password_reset, name="password_reset"),
    path(
        "password_resets/<uidb64>/<token>",
        accounts.PasswordResetConfirm.as_view(),
        name="password_reset_confirm",
    ),
    path("home", records.home, name="home"),
    # Users
    path("users", accounts.user_list, name="user_list"),
    path("users/new", accounts.user_new, name="user_new"),
    path("users/<int:pk>", accounts.user_detail, name="user_detail"),
    path("users/<int:pk>/edit", accounts.user_edit, name="user_edit"),
    path("users/<int:pk>/delete", accounts.user_delete, name="user_delete"),
    path(
        "users/<int:pk>/password_reset",
        accounts.user_send_password_reset,
        name="user_send_password_reset",
    ),
    # Trees and zones
    path("trees", records.tree_list, name="tree_list"),
    path("trees/new", records.tree_edit, name="tree_new"),
    path("trees/<int:pk>", records.tree_detail, name="tree_detail"),
    path("trees/<int:pk>/edit", records.tree_edit, name="tree_edit"),
    path("trees/<int:pk>/delete", records.tree_delete, name="tree_delete"),
    path("zones", records.zone_list, name="zone_list"),
    path("zones.csv", records.zone_csv, name="zone_csv"),
    path("zones/new", records.zone_edit, name="zone_new"),
    path("zones/<int:pk>", records.zone_detail, name="zone_detail"),
    path("zones/<int:pk>/edit", records.zone_edit, name="zone_edit"),
    path("zones/<int:pk>/delete", records.zone_delete, name="zone_delete"),
    # Adoption requests
    path("adoption_requests", records.adoption_request_list, name="adoption_request_list"),
    path("adoption_requests/new", records.adoption_request_edit, name="adoption_request_new"),
    path(
        "adoption_requests/<int:pk>",
        records.adoption_request_detail,
        name="adoption_request_detail",
    ),
    path(
        "adoption_requests/<int:pk>/edit",
        records.adoption_request_edit,
        name="adoption_request_edit",
    ),
    path(
        "adoption_requests/<int:pk>/delete",
        records.adoption_request_delete,
        name="adoption_request_delete",
    ),
    # Plantings, with their maintenance records and notes
    path("plantings", records.planting_list, name="planting_list"),
    path("plantings.csv", records.planting_csv, name="planting_csv"),
    path("plantings/new", records.planting_edit, name="planting_new"),
    path("plantings/<int:pk>", records.planting_detail, name="planting_detail"),
    path("plantings/<int:pk>/edit", records.planting_edit, name="planting_edit"),
    path("plantings/<int:pk>/delete", records.planting_delete, name="planting_delete"),
    path("plantings/<int:pk>/notes", records.note_add, name="note_add"),
    path("notes/<int:pk>/delete", records.note_delete, name="note_delete"),
    path(
        "plantings/<int:planting_pk>/maintenance_records/new",
        records.maintenance_new,
        name="maintenance_new",
    ),
    path("maintenance_records/<int:pk>", records.maintenance_detail, name="maintenance_detail"),
    path("maintenance_records/<int:pk>/edit", records.maintenance_edit, name="maintenance_edit"),
    path(
        "maintenance_records/<int:pk>/delete",
        records.maintenance_delete,
        name="maintenance_delete",
    ),
    # Reports
    path("reports/plantings", reports.plantings, name="plantings_report"),
    path("reports/plantings_results", reports.plantings_results, name="plantings_results"),
    path("reports/plantings_results.csv", reports.plantings_csv, name="plantings_results_csv"),
    path("reports/plantings_map", reports.plantings_map, name="plantings_map"),
    path("reports/adoption_requests", reports.adoption_requests, name="adoption_requests_report"),
    path(
        "reports/adoption_requests_results",
        reports.adoption_requests_results,
        name="adoption_requests_results",
    ),
    path(
        "reports/adoption_requests_results.csv",
        reports.adoption_requests_csv,
        name="adoption_requests_results_csv",
    ),
    path(
        "reports/adoption_requests_map",
        reports.adoption_requests_map,
        name="adoption_requests_map",
    ),
    # Tests of email and Google Maps
    path("system", system.system, name="system"),
    path("system/<slug:name>", system.system_check, name="system_check"),
]
