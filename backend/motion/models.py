"""세션 1개 = [분석 시작] ~ [중지] 한 번. 회차별 결과(RepResult)는 B4에서 추가."""
from django.db import models


class Session(models.Model):
    STATUS = [("RUNNING", "분석 중"), ("STOPPING", "저장 중"), ("DONE", "완료"), ("FAILED", "저장 실패")]

    server = models.CharField(max_length=20)
    model = models.CharField(max_length=60, blank=True)  # 추론에 쓴 모델 파일 (.pt / .engine) — B4 저장 때 기록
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


class RepResult(models.Model):
    """회차 1개의 판정 결과."""
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="reps")
    rep_no = models.IntegerField()
    recognized = models.CharField(max_length=10)
    score = models.FloatField()
    view = models.CharField(max_length=10)
    judge = models.CharField(max_length=5)  # OK · NG · CHECK
    reasons = models.JSONField(default=list)
    metrics = models.JSONField(default=dict)
    start_s = models.FloatField()
    end_s = models.FloatField()
    keyframe = models.FileField(upload_to="keyframes/", blank=True)  # 대표 프레임 (가장 낮게 내려간 순간)
    keypoints = models.JSONField(null=True, blank=True)  # 대표 프레임의 관절 [[x(0~1), y(0~1), conf] × 17]

    class Meta:
        ordering = ["session", "rep_no"]
