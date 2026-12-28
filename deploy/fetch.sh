#!/usr/bin/env bash
# [PC · WSL] GitHub Actions가 검사를 통과시킨 배포 파일 3개(image.tar.gz · ai.env · tag.txt)를 내려받는다.
#   사용: bash deploy/fetch.sh            → ai-ci의 가장 최근 "성공" 실행
#         bash deploy/fetch.sh <실행번호>  → 지정한 실행 (Actions 주소 .../runs/<실행번호>)
# 결과: ~/deploy_tmp/ai-<커밋번호>/ 폴더 경로를 마지막 줄에 출력 (send.sh가 이 폴더를 받는다)
set -euo pipefail
REPO=Jihoo2/MotionEval-EdgeCloud
OUT=~/deploy_tmp

latest_success_run() {
  gh run list -R "$REPO" -w ai-ci -s success -L 1 --json databaseId -q '.[0].databaseId'
}

RUN_ID=${1:-$(latest_success_run)}
[ -n "$RUN_ID" ] || { echo "성공한 ai-ci 실행이 없습니다" >&2; exit 1; }

SHA=$(gh run view "$RUN_ID" -R "$REPO" --json headSha -q .headSha)
DIR=$OUT/ai-$SHA
mkdir -p "$OUT"
[ -f "$DIR/tag.txt" ] || gh run download "$RUN_ID" -R "$REPO" -D "$OUT" >&2   # 이미 받았으면 건너뜀
for f in image.tar.gz ai.env tag.txt; do
  [ -f "$DIR/$f" ] || { echo "$DIR/$f 없음 — Artifact가 만료됐으면 Actions에서 Re-run" >&2; exit 1; }
done
echo "받음: 실행 $RUN_ID · 버전 $(cat "$DIR/tag.txt")" >&2
echo "$DIR"
