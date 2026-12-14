from django.urls import include, path

from motion.views import IndexView

urlpatterns = [
    path("", IndexView.as_view()),
    path("api/", include("motion.urls")),
]
