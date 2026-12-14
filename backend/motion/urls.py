from django.urls import path

from . import views

urlpatterns = [
    path("actions/", views.ActionListView.as_view()),
    path("references/<str:action_id>/", views.ReferenceView.as_view()),
]
