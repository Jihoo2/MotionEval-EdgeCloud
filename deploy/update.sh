#!/usr/bin/env bash
# [EC2] 새 이미지를 등록하고 추론 서버 컨테이너를 교체한다. 새 버전이 준비되지 않으면 이전 버전으로 되돌린다.
#   (수업 STEP 5-3 자동화) send.sh가 호출: bash ~/motioneval/<TAG>/update.sh <TAG>
set -euo pipefail
TAG=${1:?버전(tag) 필요}
DIR=~/motioneval/$TAG
NAME=motioneval-ai
IMAGE=motioneval-ai:$TAG
PORT=8001

health_ready() {
  curl -fsS "localhost:$PORT/health" 2>/dev/null | grep -q '"ready":true'
}

wait_ready() {
  for _ in $(seq 1 90); do health_ready && return 0; sleep 2; done   # 최대 180초 (모델 로딩)
  return 1
}

echo "이미지 등록: $IMAGE"
docker load -i "$DIR/image.tar.gz"

# 이전 컨테이너는 지우지 않고 이름만 바꿔 둔다 → 실패 시 복구용
if docker ps -a --format '{{.Names}}' | grep -qx "$NAME"; then
  docker rm -f "$NAME-old" 2>/dev/null || true
  docker stop "$NAME" && docker rename "$NAME" "$NAME-old"
fi

echo "새 컨테이너 실행"
docker run -d --name "$NAME" --restart unless-stopped \
  --env-file "$DIR/ai.env" -e APP_VERSION="$TAG" -p "$PORT:8001" "$IMAGE"

if wait_ready; then
  docker rm -f "$NAME-old" 2>/dev/null || true
  echo "$TAG" > ~/motioneval/current_tag
  echo "배포 성공: $IMAGE"
  curl -fsS "localhost:$PORT/health"; echo
else
  echo "새 버전 준비 실패 → 로그 출력 후 이전 버전으로 복구"
  docker logs --tail 50 "$NAME" || true
  docker rm -f "$NAME"
  if docker ps -a --format '{{.Names}}' | grep -qx "$NAME-old"; then
    docker rename "$NAME-old" "$NAME" && docker start "$NAME"
    echo "복구 완료: 이전 버전 $(cat ~/motioneval/current_tag 2>/dev/null || echo '?')"
  fi
  exit 1
fi

# 디스크 정리: 현재 버전 폴더만 남기고 예전 배포 파일 삭제 (이미지 tar는 1개 620MB)
find ~/motioneval -mindepth 1 -maxdepth 1 -type d ! -name "$TAG" -exec rm -rf {} +
docker image prune -f >/dev/null
