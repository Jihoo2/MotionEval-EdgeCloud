#!/usr/bin/env bash
# [PC · WSL] EC2를 다시 켠 뒤 바뀐 공인 IP를 한 번에 반영한다.
#   사용: bash deploy/set_ip.sh <새 IP>
#   하는 일: ① deploy/ec2.env 수정 ② K8s ConfigMap의 aws 주소 수정 + django·celery 재시작 ③ 추론 서버 응답 확인
set -euo pipefail
cd "$(dirname "$0")"
IP=${1:?사용: bash deploy/set_ip.sh <새 IP>}

echo "[1/3] ec2.env → EC2_IP=$IP"
sed -i "s/^EC2_IP=.*/EC2_IP=$IP/" ec2.env

echo "[2/3] K8s 추론 서버 목록 수정 → django · celery 재시작"
kubectl -n motioneval patch configmap motioneval-config --type merge \
  -p "{\"data\":{\"INFER_SERVERS\":\"pc=http://localhost:8001,aws=http://$IP:8001\"}}"
kubectl -n motioneval rollout restart deployment/django deployment/celery
kubectl -n motioneval rollout status deployment/django --timeout=180s
kubectl -n motioneval rollout status deployment/celery --timeout=180s

echo "[3/3] 추론 서버 확인 (컨테이너가 자동 시작될 때까지 최대 3분)"
for i in $(seq 36); do
  if curl -s --max-time 3 "http://$IP:8001/health" | grep -q '"ready":true'; then
    curl -s "http://$IP:8001/health"; echo; echo "완료: aws = http://$IP:8001"; exit 0
  fi
  sleep 5
done
echo "응답 없음 — 보안 그룹 '내 IP'가 바뀌었는지, 인스턴스가 실행 중인지 확인" >&2; exit 1
