from django.urls import path

from . import views

urlpatterns = [
    path("servers/", views.ServerListView.as_view()),
    path("actions/", views.ActionListView.as_view()),
    path("references/<str:action_id>/", views.ReferenceView.as_view()),
    path("sessions/", views.SessionsView.as_view()),
    path("sessions/active/", views.ActiveSessionView.as_view()),
    path("sessions/stats/", views.SessionStatsView.as_view()),
    path("sessions/<int:pk>/", views.SessionDetailView.as_view()),
    path("sessions/<int:pk>/stop/", views.SessionStopView.as_view()),
]
