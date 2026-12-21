#!/usr/bin/env bash
# K8s 모드 끄기: port-forward 종료 → minikube 정지 (데이터 · 배포 설정은 유지, delete 하지 않음)
pkill -f "while true; do kubectl -n motioneval port-forward" || true   # 재연결 반복문 먼저
pkill -f "kubectl -n motioneval port-forward" || true
minikube stop
minikube status || true
