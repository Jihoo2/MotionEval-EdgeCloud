#!/usr/bin/env bash
# K8s 모드 한 번에 켜기 (수업 13 「켜는 법」을 우리 프로젝트에 맞춤)
#   minikube 시작 → 4개 서비스 Ready 대기 → port-forward 2개를 백그라운드로 (끊기면 자동 재연결) → 상태 확인
# 전제: Docker Desktop 실행, 로컬 runserver · celery는 꺼 둠 (8000 포트 충돌)
#       Prometheus · Grafana는 compose로: docker compose up -d prometheus grafana
# 사용: bash scripts/start_k8s.sh      끄기: bash scripts/stop_k8s.sh
set -e
NS=motioneval
LOG=/tmp/motioneval-pf

minikube start
for d in redis django celery; do
  kubectl -n $NS rollout status deployment/$d --timeout=300s
done
kubectl -n $NS rollout status statefulset/postgres --timeout=300s
# 재시작 직후에는 rollout이 이미 끝난 것으로 나오므로 Pod 준비(Ready)를 따로 기다린다
kubectl -n $NS wait --for=condition=Ready pod --all --timeout=300s

mkdir -p $LOG
pkill -f "while true; do kubectl -n $NS port-forward" || true   # 재연결 반복문 먼저
pkill -f "kubectl -n $NS port-forward" || true
# Pod가 바뀌면 port-forward가 끊기므로 무한 재연결 (docs/12 문제 해결 표)
nohup bash -c "while true; do kubectl -n $NS port-forward --address 0.0.0.0 svc/django 8000:8000; sleep 1; done" > $LOG/django.log 2>&1 &
nohup bash -c "while true; do kubectl -n $NS port-forward --address 0.0.0.0 svc/celery-metrics 9101:9101; sleep 1; done" > $LOG/celery.log 2>&1 &
sleep 3

kubectl -n $NS get pods
echo "--- Django /health/"
curl -fsS localhost:8000/health/ && echo
echo "--- 추론 서버 (PC) /health"
curl -fsS localhost:8001/health | grep -o '"ready":[a-z]*' || echo "추론 서버가 꺼져 있습니다 (ai_service에서 uvicorn 실행)"
echo "완료: http://localhost:8000  ·  port-forward 로그 $LOG"
