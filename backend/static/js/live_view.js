// 실제 동작 패널: 추론 서버가 분석한 프레임 + 그 프레임의 관절 오버레이 (영상과 관절 시점이 항상 같음)
const BONES = [
  [5, 6], [5, 7], [7, 9], [6, 8], [8, 10], [5, 11], [6, 12],
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16],
];
const CONF_MIN = 0.5;

const img = document.getElementById("cam");
const canvas = document.getElementById("overlay");
const msg = document.getElementById("live-msg");
const countEl = Object.assign(document.createElement("div"), { className: "countdown" });  // 카운트다운 숫자 (영상 위)
countEl.style.display = "none";
img.parentElement.appendChild(countEl);

// 분석한 프레임 표시 → 이미지가 그려진 뒤 같은 프레임의 관절을 그림
export function showFrame(latest) {
  if (!latest.jpg) return;
  hideCountdown();
  img.onload = () => drawOverlay(latest.keypoints);
  img.src = `data:image/jpeg;base64,${latest.jpg}`;
  img.style.display = "";
  msg.style.display = "none";
}

// 대기 메시지 표시 (시작 전 · 첫 프레임 전 · 중지 후)
export function showMessage(text) {
  hideCountdown();
  img.style.display = "none";
  img.removeAttribute("src");
  clearOverlay();
  msg.textContent = text;
  msg.style.display = "";
}

// 카운트다운 중: IP Webcam 원본 영상을 그대로 보여 주고(분석 안 함) 숫자를 겹쳐 표시 → 화면 보며 자리 잡기
export function showCountdown(cameraUrl, sec) {
  if (img.dataset.preview !== cameraUrl) {
    img.onload = null;
    clearOverlay();
    img.src = cameraUrl;  // MJPEG 스트림을 브라우저가 직접 재생
    img.dataset.preview = cameraUrl;
  }
  img.style.display = "";
  msg.style.display = "none";
  countEl.innerHTML = `<b>${sec}</b><span>자리로 이동해 바로 서 주세요</span>`;
  countEl.style.display = "";
}

// 카운트다운 끝: 원본 영상 연결을 끊고 숫자 숨김
export function hideCountdown() {
  if (img.dataset.preview) {
    delete img.dataset.preview;
    img.removeAttribute("src");
  }
  countEl.style.display = "none";
}

// object-fit: contain으로 표시된 영상의 실제 위치·크기
function imageRect() {
  const cw = canvas.clientWidth, ch = canvas.clientHeight;
  const iw = img.naturalWidth || cw, ih = img.naturalHeight || ch;
  const s = Math.min(cw / iw, ch / ih);
  return { x: (cw - iw * s) / 2, y: (ch - ih * s) / 2, w: iw * s, h: ih * s };
}

// 오버레이 지우기 (캔버스 크기도 패널에 맞춤)
export function clearOverlay() {
  canvas.width = canvas.clientWidth;
  canvas.height = canvas.clientHeight;
  return canvas.getContext("2d");
}

// 관절 그리기: keypoints = [[x(0~1), y(0~1), conf] × 17]
export function drawOverlay(keypoints) {
  const ctx = clearOverlay();
  if (!keypoints) return;
  const r = imageRect();
  const pt = ([x, y]) => [r.x + x * r.w, r.y + y * r.h];
  const ok = i => keypoints[i][2] >= CONF_MIN;
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = 3;
  BONES.filter(([a, b]) => ok(a) && ok(b)).forEach(([a, b]) => {
    ctx.beginPath();
    ctx.moveTo(...pt(keypoints[a]));
    ctx.lineTo(...pt(keypoints[b]));
    ctx.stroke();
  });
  ctx.fillStyle = "#f472b6";
  keypoints.forEach((k, i) => {
    if (i < 5 || !ok(i)) return;
    const [x, y] = pt(k);
    ctx.beginPath();
    ctx.arc(x, y, 5, 0, Math.PI * 2);
    ctx.fill();
  });
}
