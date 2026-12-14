from rest_framework import serializers

from .models import Session


class SessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Session
        fields = "__all__"
        read_only_fields = ["status", "started_at", "ended_at", "rep_count", "ok_count",
                            "avg_fps", "avg_infer_ms", "avg_latency_ms"]
