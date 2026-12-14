from rest_framework import serializers

from .models import RepResult, Session


class SessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Session
        fields = "__all__"
        read_only_fields = ["model", "status", "started_at", "ended_at", "rep_count", "ok_count",
                            "avg_fps", "avg_infer_ms", "avg_latency_ms"]


class RepResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = RepResult
        exclude = ["id", "session"]


class SessionDetailSerializer(SessionSerializer):
    reps = RepResultSerializer(many=True, read_only=True)
