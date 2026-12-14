"""화면과 API View. 클래스 하나가 버튼 단계 하나를 맡는다."""
from django.conf import settings
from django.db.models import Avg, Count, Sum
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.generic import TemplateView
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Session
from .serializers import SessionDetailSerializer, SessionSerializer
from .tasks import save_session


class IndexView(TemplateView):
    """화면1 동작 분석 페이지."""
    template_name = "index.html"


class HistoryView(TemplateView):
    """화면2 판정 이력 페이지 (B5)."""
    template_name = "history.html"


class ServerListView(APIView):
    """B1. 추론 서버 목록을 반환한다."""

    def get(self, request):
        return Response([{"name": n, "url": u} for n, u in settings.INFER_SERVERS.items()])


class ActionListView(APIView):
    """B2-1. 동작 목록을 반환한다."""

    def get(self, request):
        return Response([{"id": aid, "label": label} for aid, label in settings.ACTIONS.items()])


class ReferenceView(APIView):
    """B2-2. 기준 동작 JSON(reference/<action>.json)을 그대로 반환한다."""

    def get(self, request, action_id):
        path = settings.REFERENCE_DIR / f"{action_id}.json"
        if action_id not in settings.ACTIONS or not path.exists():
            raise Http404("기준 동작 파일이 없습니다.")
        return FileResponse(open(path, "rb"), content_type="application/json")


class SessionsView(APIView):
    """B5-1. 최근 세션 목록 (GET) / B3-2. 세션 만들기 (POST)."""

    def get(self, request):
        limit = int(request.query_params.get("limit", 50))
        return Response(SessionSerializer(Session.objects.filter(status__in=["DONE", "FAILED"])[:limit], many=True).data)

    def post(self, request):
        """실행 중 세션은 하나만 두므로 이전 세션은 끝낸다."""
        ser = SessionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if ser.validated_data["server"] not in settings.INFER_SERVERS:
            return Response({"detail": "알 수 없는 추론 서버입니다."}, status=status.HTTP_400_BAD_REQUEST)
        Session.objects.filter(status="RUNNING").update(status="DONE", ended_at=timezone.now())
        return Response(SessionSerializer(ser.save()).data, status=status.HTTP_201_CREATED)


class ActiveSessionView(APIView):
    """B3-5. 캡처 에이전트용: 실행 중 세션과 추론 서버 주소. 없으면 204."""

    def get(self, request):
        sess = Session.objects.filter(status="RUNNING").first()
        if sess is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response({**SessionSerializer(sess).data, "server_url": settings.INFER_SERVERS[sess.server]})


class SessionStopView(APIView):
    """B4-2. 세션을 끝내고 저장 작업을 Redis에 등록한다 (HTTP 202: 접수만 하고 바로 응답)."""

    def post(self, request, pk):
        sess = get_object_or_404(Session, pk=pk, status="RUNNING")
        sess.status, sess.ended_at = "STOPPING", timezone.now()
        sess.save(update_fields=["status", "ended_at"])
        save_session.apply_async(args=[sess.id], countdown=settings.SAVE_DELAY_S)
        return Response(SessionSerializer(sess).data, status=status.HTTP_202_ACCEPTED)


class SessionDetailView(APIView):
    """B4-5. 세션 상태와 회차별 결과 (저장 완료 확인용)."""

    def get(self, request, pk):
        return Response(SessionDetailSerializer(get_object_or_404(Session, pk=pk)).data)


class SessionStatsView(APIView):
    """B5-2. 추론 서버·모델별 평균 성능 비교 (PC vs Jetson .pt vs Jetson TensorRT vs AWS G5)."""

    def get(self, request):
        rows = (Session.objects.filter(status="DONE", rep_count__gt=0).values("server", "model")
                .annotate(sessions=Count("id"), reps=Sum("rep_count"), ok=Sum("ok_count"),
                          fps=Avg("avg_fps"), infer_ms=Avg("avg_infer_ms"), latency_ms=Avg("avg_latency_ms"))
                .order_by("server", "model"))
        return Response(list(rows))
