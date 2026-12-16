from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from motion.health import health
from motion.metrics import metrics_view
from motion.pipeline_metrics import pipeline_metrics
from motion.views import HistoryView, IndexView

urlpatterns = [
    path("", IndexView.as_view()),
    path("history/", HistoryView.as_view()),
    path("api/", include("motion.urls")),
    path("health/", health),  # PostgreSQL · Redis 연결 확인 (K8s readinessProbe · smoke test)
    path("metrics", metrics_view),  # Prometheus 수집 (끝 슬래시 없음)
    path("pipeline-metrics", pipeline_metrics),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
