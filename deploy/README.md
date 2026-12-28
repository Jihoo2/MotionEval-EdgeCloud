# deploy/ — 추론 서버 AWS EC2 배포 (수업 14 STEP 3 · 5 · 6)

추론 서버(FastAPI)만 EC2에 올리고, 나머지(Django · Celery · DB · 모니터링)는 PC(K8s)에 그대로 둔다.
EC2에 올라간 서버는 B1 「추론 서버 선택」에 `aws`로 추가되어 PC(GPU)와 FPS · 지연을 비교한다.

```
코드 수정 → git push → ai-ci (빌드 · probe.py 검사) → Artifact ai-<커밋>
   → fetch.sh (PC로 내려받기) → send.sh (EC2로 전송) → update.sh (EC2에서 교체 · 실패 시 복구)
   watch.sh = 위 과정을 30초마다 자동 실행 (CD)
```

| 파일 | 실행 위치 | 역할 |
|---|---|---|
| `ec2.env.example` | — | EC2 주소 · 계정 · 키 경로 양식. 복사해서 `ec2.env`로 사용 (**Git 제외**) |
| `fetch.sh` | PC · WSL | 성공한 ai-ci 실행의 파일 3개(`image.tar.gz` · `ai.env` · `tag.txt`) 내려받기 |
| `send.sh` | PC · WSL | 파일 3개 + `update.sh`를 EC2로 보내고 실행 (STEP 5-2 자동화) |
| `update.sh` | EC2 | 이미지 등록 → 컨테이너 교체 → `/health` 준비 확인 → 실패하면 이전 버전 복구 (STEP 5-3 자동화) |
| `watch.sh` | PC · WSL | 새 성공 실행을 감시해 자동 배포 (STEP 6, CD) |

## 1. EC2 준비 (STEP 3, 최초 1회)

| 항목 | 값 | 이유 |
|---|---|---|
| 리전 | 아시아 태평양(시드니) `ap-southeast-2` | 무료 플랜 계정은 시드니로 고정 (서울은 유료 전환 필요). 왕복 약 0.2초 |
| AMI | Ubuntu 24.04 LTS | 수업과 동일 |
| 사양 | 「프리 티어 사용 가능」 중 메모리 4GB 이상 권장 (사용: `c7i-flex.large`) | PyTorch + YOLO CPU 추론 (1GB는 부족) |
| 스토리지 | 20GB | 이미지 tar 620MB + 풀린 이미지 약 1.7GB + 교체 시 이전 버전 |
| 키 페어 | `motioneval-ec2` (.pem) → WSL `~/.ssh/`, `chmod 600` | **Git · 채팅에 올리지 않음** |
| 보안 그룹 | 22 (SSH) · 8001 (추론) — 소스 **내 IP만** | 집 · 학원 IP가 다르면 규칙 추가 |

```bash
# PC · WSL: 키 파일 옮기기 (Windows 다운로드 폴더 → WSL)
mkdir -p ~/.ssh && cp /mnt/c/Users/user1/Downloads/motioneval-ec2.pem ~/.ssh/ && chmod 600 ~/.ssh/motioneval-ec2.pem
cp deploy/ec2.env.example deploy/ec2.env   # EC2_IP만 채우기
source deploy/ec2.env && ssh -i ~/.ssh/motioneval-ec2.pem ubuntu@$EC2_IP

# EC2: Docker 설치 (STEP 3-4)
sudo apt update && sudo apt install -y docker.io curl
sudo usermod -aG docker ubuntu && exit       # 다시 접속해야 docker 권한 적용
```

## 2. 수동 배포 (STEP 5, 최초 1회)

```bash
DIR=$(bash deploy/fetch.sh)          # 최근 성공 실행 내려받기
bash deploy/send.sh "$DIR"           # EC2로 보내고 교체
curl -s http://$EC2_IP:8001/health   # "ready":true, "server":"aws"
```

## 3. 로컬 화면에 연결 (STEP 5-4)

K8s ConfigMap의 추론 서버 목록에 `aws`를 추가한다. Celery Pod도 공인 IP로 바로 접속하므로 `INFER_SERVERS_INTERNAL`은 그대로 둔다.

```bash
kubectl -n motioneval patch configmap motioneval-config --type merge \
  -p "{\"data\":{\"INFER_SERVERS\":\"pc=http://localhost:8001,aws=http://$EC2_IP:8001\"}}"
kubectl -n motioneval rollout restart deployment/django deployment/celery
```

→ 브라우저 B1에서 `aws` 선택 → 분석 → B5 통계에서 pc · aws 비교

## 4. 자동 배포 (STEP 6 · 7)

```bash
bash deploy/watch.sh                 # 켜 둔 채로 다른 터미널에서 ai_service 코드 수정 → push
```

## 비용 · 보안 주의

- 무료 플랜 크레딧(100달러) 안에서만 과금. **안 쓸 때는 인스턴스 「중지」** (중지하면 퍼블릭 IP가 바뀜 → `ec2.env` · ConfigMap 수정)
- `ec2.env` · `*.pem`은 `.gitignore`에 등록됨. 캡처에 IP · 키가 보이지 않게


## EC2를 다시 켰을 때 (공인 IP 변경)

중지 → 시작하면 공인 IP가 바뀐다. 콘솔에서 새 **퍼블릭 IPv4 주소**를 확인한 뒤:

```bash
bash deploy/set_ip.sh <새 IP>
```

`ec2.env`, K8s ConfigMap(`aws=`), django · celery 재시작, `/health` 확인까지 한 번에 한다. 컨테이너는 `--restart unless-stopped`라 EC2가 켜지면 자동 실행된다.
