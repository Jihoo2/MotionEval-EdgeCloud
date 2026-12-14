from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from motion.views import HistoryView, IndexView

urlpatterns = [
    path("", IndexView.as_view()),
    path("history/", HistoryView.as_view()),
    path("api/", include("motion.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
