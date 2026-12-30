#!/usr/bin/env bash
# 시연 한 번에 끄기: Pi 알림 → 터널 → 추론 서버 → K8s
cd "$(dirname "$0")/.."
if [ -f edge/pi.env ]; then
  source edge/pi.env
  ssh -o BatchMode=yes -o ConnectTimeout=5 "$PI_HOST" "pkill -f '[p]ython3 -u app.py'" 2>/dev/null || true
  pkill -f "[s]sh -fNT.*18000:127.0.0.1:8000" || true
fi
pkill -f "[u]vicorn main:app --host 0.0.0.0 --port 8001" || true
bash scripts/stop_k8s.sh
echo "모두 끔"
