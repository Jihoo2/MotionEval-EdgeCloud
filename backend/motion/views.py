"""화면과 API View. 함수(클래스) 하나가 버튼 단계 하나를 맡는다."""
from django.conf import settings
from django.http import FileResponse, Http404
from django.views.generic import TemplateView
from rest_framework.response import Response
from rest_framework.views import APIView


class IndexView(TemplateView):
    """화면1 동작 분석 페이지."""
    template_name = "index.html"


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
