# Pi 자세 알림 (MotionEval · 수업 16_02 방식)

운동 중 회차가 끝날 때마다 판정을 Pi에 알린다. **자세 오류(NG)는 빨강, 판정 보류(CHECK)는 노랑, 정확(OK)은 초록.**
Pi는 PC에서 결과를 **가져오기만(pull)** 한다 → PC 코드 수정 없음, Pi가 꺼져도 PC 판정에는 영향 없음.

```
[PC]  Django 8000 · 추론 서버 8001
        │  SSH 터널 (PC에서 실행)
        ▼
[Pi]  app.py ── 0.5초마다 ① Django: 실행 중 세션?  ② 추론 서버: 최신 회차 판정
        ├─ Pi 모니터(터미널): 색 있는 한 줄 알림
        └─ 웹 화면 :8080  ← PC 브라우저 http://localhost:18080
```

| 파일 | 역할 |
|---|---|
| `rules.py` | 회차 판정 → (단계, 제목, 이유) |
| `app.py` | 조회 · 새 회차 감지 · 터미널 출력 · `/` 화면, `/state` 상태 JSON |
| `index.html` | 0.5초마다 `/state` → 색 · 제목 · 이유 · 최근 8회 · NG/CHECK 깜빡임 |

파이썬 기본 라이브러리만 사용 (Pi에서 `pip install` 불필요).

## 한 번에 켜기 (추천)

터미널 4~5개를 띄우는 대신, 추론 서버 · 터널 · Pi 알림을 백그라운드로 실행한다.

**처음 1번만 — 비밀번호 없이 접속 (SSH 키)**
```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519     # 이미 있으면 덮어쓰지 말고 n
ssh-copy-id jihoo-22@192.168.40.191                  # Pi 비밀번호 1번 입력
ssh -o BatchMode=yes jihoo-22@192.168.40.191 hostname   # 비밀번호 없이 jihoo-22가 나오면 성공
cp edge/pi.env.example edge/pi.env                   # Pi IP가 바뀌면 이 파일만 수정
ssh jihoo-22@192.168.40.191 mkdir -p rpi_alert
```

**매번**
```bash
bash scripts/start_all.sh    # K8s → 추론 서버 → 터널 → Pi 알림 (Pi가 없으면 Pi만 건너뜀)
bash scripts/stop_all.sh     # 전부 끄기
```
브라우저 `http://localhost:18080`, 로그는 PC `/tmp/motioneval/ai.log` · Pi `~/rpi_alert/app.log`.

## 실행 순서 (터미널을 따로 띄워 볼 때)

**① PC · WSL 터미널 A** — K8s · 추론 서버 켜기
```bash
bash scripts/start_k8s.sh
cd ai_service && SERVER_NAME=pc uvicorn main:app --host 0.0.0.0 --port 8001   # 다른 터미널
```

**② PC · WSL 터미널 B** — 파일 보내기 → 터널 (터널 창은 계속 켜 둠)
```bash
PI_HOST="<Pi 계정>@<Pi IP>"
scp -r edge/rpi_alert "$PI_HOST":~/
ssh -NT -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
  -R 127.0.0.1:18000:127.0.0.1:8000 \
  -R 127.0.0.1:18001:127.0.0.1:8001 \
  -L 127.0.0.1:18080:127.0.0.1:8080 "$PI_HOST"
```

**③ Pi** (SSH 또는 VS Code Remote-SSH 터미널)
```bash
curl -fsS http://127.0.0.1:18000/health/     # 터널 확인 → {"status": "ok", ...}
cd ~/rpi_alert && python3 -u app.py
```

**④ 확인** — PC 브라우저 `http://localhost:18080` 을 열고, PC에서 녹화 영상으로 세션 진행
```bash
python tools/smoke_test.py --video test_videos/TEST_S01_A008_T01_side.mp4 --action A008 --seconds 600
```
회차마다 화면 색과 Pi 터미널 줄이 바뀌면 성공 (A008 영상: 4회 · OK 2회).

## 설정 (환경변수)

| 이름 | 기본값 | 설명 |
|---|---|---|
| `DJANGO_URL` | `http://127.0.0.1:18000` | 터널로 연결한 Django |
| `AI_URL` | `http://127.0.0.1:18001` | 추론 서버 (aws 서버를 쓸 때는 EC2 주소) |
| `POLL_S` | `0.5` | 조회 간격(초) |
| `PORT` | `8080` | Pi 웹 화면 포트 |

## 오류 처리

| 상황 | 화면 |
|---|---|
| 실행 중 세션 없음 | 회색 "대기 중" |
| 터널이 끊김 · PC가 꺼짐 | 회색 "PC 연결 끊김 (터널 확인)" — 계속 다시 시도, 연결되면 자동 복구 |
| 브라우저 ↔ Pi 끊김 | "Pi 서버 연결 끊김" |
