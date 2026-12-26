from django.urls import path

from . import internal

urlpatterns = [
    path("runner/sync/", internal.RunnerSyncView.as_view()),
    path("runner/runs/<uuid:run_id>/spec/", internal.RunnerSpecView.as_view()),
    path("runner/runs/<uuid:run_id>/image/", internal.RunnerImageView.as_view()),
    path("stage/<uuid:run_id>/state/", internal.StageStateView.as_view()),
    path("stage/<uuid:run_id>/dashboard/", internal.StageSnapshotView.as_view()),
    path("stage/<uuid:run_id>/features/", internal.StageFeaturesView.as_view()),
]
