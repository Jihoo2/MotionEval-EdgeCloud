#!/usr/bin/env bash
# [PC · WSL] 배포 파일 3개 + update.sh 를 EC2로 보내고, EC2에서 update.sh를 실행한다. (수업 STEP 5-2 자동화)
#   사용: bash deploy/send.sh ~/deploy_tmp/ai-<커밋번호>
#   전제: deploy/ec2.env 작성, EC2에 Docker 설치 (STEP 3-4)
set -euo pipefail
cd "$(dirname "$0")"
source ./ec2.env
DIR=${1:?배포 폴더를 지정하세요 (fetch.sh 출력)}
TAG=$(cat "$DIR/tag.txt")
KEY=${EC2_KEY/#\~/$HOME}
SSH="ssh -i $KEY -o StrictHostKeyChecking=accept-new $EC2_USER@$EC2_IP"
REMOTE=motioneval/$TAG

echo "[1/3] EC2 폴더 준비: ~/$REMOTE"
$SSH "mkdir -p ~/$REMOTE"

echo "[2/3] 파일 전송 (이미지 약 620MB — 회선에 따라 수 분)"
scp -i "$KEY" "$DIR/image.tar.gz" "$DIR/ai.env" "$DIR/tag.txt" update.sh "$EC2_USER@$EC2_IP:$REMOTE/"

echo "[3/3] EC2에서 컨테이너 교체"
$SSH "bash ~/$REMOTE/update.sh $TAG"

echo "완료: http://$EC2_IP:$AI_PORT/health"
