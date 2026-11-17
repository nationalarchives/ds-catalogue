from django.urls import path

from app.records import views

urlpatterns = [
    path(
        r"id/<id>/",
        views.RecordDetailView.as_view(),
        name="details",
    ),
    path(
        r"id/<id>/related/",
        views.RelatedRecordsView.as_view(),
        name="related",
    ),
    path(
        r"id/<id>/help/",
        views.RecordsHelpView.as_view(),
        name="help",
    ),
    path(
        r"id/<id>/records/",
        views.ChildRecordsView.as_view(),
        name="child_records",
    ),
    path(
        r"explore/<id>/",
        views.BrowseView.as_view(),
        name="browse",
    ),
    # TODO: Implement record_details_by_ref once Rosetta has support
    # path(
    #     r"ref/<path:reference>/",
    #     views.record_detail_by_reference,
    # ),
]
