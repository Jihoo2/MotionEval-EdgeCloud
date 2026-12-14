"""세션 1개 = [분석 시작] ~ [중지] 한 번. 회차별 결과(RepResult)는 B4에서 추가."""
from django.db import models


class Session(models.Model):
    STATUS = [("RUNNING", "분석 중"), ("STOPPING", "저장 중"), ("DONE", "완료")]

    server = models.CharField(max_length=20)
    action = models.CharField(max_length=10)
    camera_url = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=STATUS, default="RUNNING")
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    rep_count = models.IntegerField(null=True, blank=True)
    ok_count = models.IntegerField(null=True, blank=True)
    avg_fps = models.FloatField(null=True, blank=True)
    avg_infer_ms = models.FloatField(null=True, blank=True)
    avg_latency_ms = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
