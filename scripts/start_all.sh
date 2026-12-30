#!/usr/bin/env bash
# 시연 한 번에 켜기: K8s → 추론 서버(백그라운드) → Pi 알림(터널 + Pi에서 app.py, 백그라운드)
#   사용: bash scripts/start_all.sh        끄기: bash scripts/stop_all.sh
#   전제: Pi SSH 키 등록 1회 (edge/rpi_alert/README.md "비밀번호 없이 접속"), edge/pi.env 작성
#   Pi가 없으면 K8s · 추론 서버만 켜고 넘어간다.
set -e
cd "$(dirname "$0")/.."
LOG=/tmp/motioneval

stop_ai() {
  # 이전 추론 서버를 끄고 8001 포트가 빌 때까지 기다린다 (최대 20초).
  pkill -f "[u]vicorn main:app --host 0.0.0.0 --port 8001" || true
  for i in $(seq 40); do curl -fsS localhost:8001/health > /dev/null 2>&1 || return 0; sleep 0.5; done
}

start_ai() {
  # 추론 서버를 백그라운드로 실행하고, 그 프로세스가 살아 있는 채로 준비될 때까지 기다린다.
  stop_ai
  cd ai_service
  SERVER_NAME=pc nohup ../.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8001 > $LOG/ai.log 2>&1 &
  local pid=$!
  cd ..
  for i in $(seq 90); do
    kill -0 $pid 2>/dev/null || { echo "추론 서버 실행 실패 → tail $LOG/ai.log"; return 1; }
    curl -fsS localhost:8001/health > /dev/null 2>&1 && { echo "추론 서버 :8001 준비 (PID $pid, 로그 $LOG/ai.log)"; return 0; }
    sleep 1
  done
  echo "추론 서버가 90초 안에 준비되지 않음 → tail $LOG/ai.log"; return 1
}

start_tunnel() {
  # PC ↔ Pi SSH 터널을 백그라운드로 연다 (-f).
  pkill -f "[s]sh -fNT.*18000:127.0.0.1:8000" || true
  ssh -fNT -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
    -R 127.0.0.1:18000:127.0.0.1:8000 -R 127.0.0.1:18001:127.0.0.1:8001 \
    -L 127.0.0.1:18080:127.0.0.1:8080 "$PI_HOST"
}

start_pi_app() {
  # 최신 파일을 보내고 Pi에서 app.py를 백그라운드로 실행한다 (로그: Pi의 ~/rpi_alert/app.log).
  # 끄기와 켜기를 따로 보낸다: 한 줄에 같이 쓰면 pkill이 같은 줄의 'python3 -u app.py'를 보고 자기 셸을 끈다.
  scp -q -o BatchMode=yes edge/rpi_alert/*.py edge/rpi_alert/index.html "$PI_HOST":~/rpi_alert/
  ssh -o BatchMode=yes "$PI_HOST" "pkill -f '[p]ython3 -u app.py'" || true
  ssh -o BatchMode=yes "$PI_HOST" "cd ~/rpi_alert; nohup python3 -u app.py > app.log 2>&1 < /dev/null &"
  sleep 2
  ssh -o BatchMode=yes "$PI_HOST" "head -1 ~/rpi_alert/app.log"
  echo "Pi 알림: 브라우저 http://localhost:18080  ·  Pi 로그 보기: ssh $PI_HOST tail -f rpi_alert/app.log"
}

start_pi() {
  # edge/pi.env가 있고 Pi에 접속되면 터널 + 알림을 켠다.
  [ -f edge/pi.env ] || { echo "edge/pi.env 없음 → Pi 건너뜀"; return; }
  source edge/pi.env
  if ssh -o BatchMode=yes -o ConnectTimeout=5 "$PI_HOST" true 2>/dev/null; then
    start_tunnel && echo "터널 연결 (Pi 18000·18001 → PC, PC 18080 → Pi)" && start_pi_app
  else
    echo "Pi 접속 실패 → Pi 건너뜀 (전원 · Wi-Fi · SSH 키 확인)"
  fi
}

mkdir -p $LOG
bash scripts/start_k8s.sh
start_ai
start_pi
echo "모두 켬. 시연: python tools/smoke_test.py --video <영상> --action A008 --seconds 600"
