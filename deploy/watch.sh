#!/usr/bin/env bash
# [PC · WSL] CD: 30초마다 ai-ci의 새 "성공" 실행을 확인하고, 새 것이 있으면 fetch → send 로 EC2에 자동 배포한다.
#   사용: bash deploy/watch.sh      (멈추기: Ctrl+C)
#   흐름: 코드 수정 → git push → ai-ci 검사 통과 → (이 스크립트) 내려받기 → EC2 교체
#   검사에 실패한 커밋은 "성공" 목록에 없으므로 배포되지 않는다.
set -euo pipefail
cd "$(dirname "$0")"
REPO=Jihoo2/MotionEval-EdgeCloud
STATE=~/deploy_tmp/.last_deployed_run
FAILED=~/deploy_tmp/.failed_run          # 실패한 실행은 다시 시도하지 않음 (620MB 반복 전송 방지)
mkdir -p ~/deploy_tmp

latest_success_run() {
  gh run list -R "$REPO" -w ai-ci -s success -L 1 --json databaseId -q '.[0].databaseId'
}

echo "감시 시작 (30초 간격). 마지막 배포: $(cat "$STATE" 2>/dev/null || echo 없음)"
while true; do
  RUN_ID=$(latest_success_run || true)
  if [ -n "$RUN_ID" ] && [ "$RUN_ID" != "$(cat "$STATE" 2>/dev/null)" ] \
     && [ "$RUN_ID" != "$(cat "$FAILED" 2>/dev/null)" ]; then
    echo "$(date '+%H:%M:%S') 새 성공 실행 $RUN_ID → 배포 시작"
    if DIR=$(bash fetch.sh "$RUN_ID") && bash send.sh "$DIR"; then
      echo "$RUN_ID" > "$STATE"
      echo "$(date '+%H:%M:%S') 배포 완료"
    else
      echo "$RUN_ID" > "$FAILED"
      echo "$(date '+%H:%M:%S') 배포 실패 — EC2는 이전 버전 유지. 원인을 고쳐 다시 push하면 새 실행으로 재시도"
    fi
  fi
  sleep 30
done
