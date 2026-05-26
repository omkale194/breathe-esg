from django.urls import path
from . import views

urlpatterns = [
    path("ingest/upload/", views.IngestionUploadView.as_view(), name="ingest-upload"),
    path("ingest/runs/", views.IngestionRunListView.as_view(), name="ingest-runs"),
    path("ingest/runs/<uuid:pk>/", views.IngestionRunDetailView.as_view(), name="ingest-run-detail"),
    path("emissions/", views.EmissionRowListView.as_view(), name="emission-rows"),
    path("emissions/<uuid:pk>/review/", views.EmissionRowReviewView.as_view(), name="emission-review"),
    path("emissions/bulk-lock/", views.BulkLockView.as_view(), name="bulk-lock"),
    path("dashboard/stats/", views.DashboardStatsView.as_view(), name="dashboard-stats"),
]
