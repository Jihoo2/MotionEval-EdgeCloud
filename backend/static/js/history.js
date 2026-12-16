// 화면2 판정 이력 (B5): 서버별 비교 · 세션 목록 · 회차 결과(NG 회차 리뷰)
const $ = id => document.getElementById(id);
const BONES = [
  [5, 6], [5, 7], [7, 9], [6, 8], [8, 10], [5, 11], [6, 12],
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16],
];
const CONF_MIN = 0.5;
const VIEW_LABEL = { front: "정면", diag: "사선", side: "측면" };
let actions = {}, refCache = {}, currentReps = [], currentAction = null;

async function api(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url} → ${res.status}`);
  return res.json();
}

const num = (v, unit = "") => (v == null ? "-" : `${Math.round(v * 10) / 10}${unit}`);

// ---------- B5-2. 추론 서버별 비교 ----------
async function loadStats() {
  const rows = await api("/api/sessions/stats/");
  $("stats-table").innerHTML =
    "<tr><th>추론 서버</th><th>모델</th><th>세션</th><th>회차</th><th>OK 비율</th><th>평균 FPS</th><th>평균 판정시간</th><th>평균 네트워크 지연</th></tr>" +
    rows.map(r => `<tr><td><b>${r.server}</b></td><td>${r.model || "-"}</td><td>${r.sessions}</td><td>${r.reps}</td>` +
      `<td>${num((r.ok / r.reps) * 100, "%")}</td><td>${num(r.fps)}</td>` +
      `<td>${num(r.infer_ms, "ms")}</td><td>${num(r.latency_ms, "ms")}</td></tr>`).join("");
}

// ---------- B5-1. 세션 목록 ----------
async function loadHistory() {
  const sessions = await api("/api/sessions/?limit=50");
  $("session-table").innerHTML =
    "<tr><th>#</th><th>시각</th><th>서버</th><th>동작</th><th>OK / 회차</th><th>FPS</th></tr>" +
    sessions.map(s => `<tr data-id="${s.id}"><td>${s.id}</td>` +
      `<td>${new Date(s.started_at).toLocaleString("ko-KR")}</td><td>${s.server}</td>` +
      `<td>${actions[s.action] ?? s.action}</td>` +
      `<td>${s.status === "FAILED" ? '<b class="NG">저장 실패</b>' : `${s.ok_count ?? 0} / ${s.rep_count ?? 0}`}</td>` +
      `<td>${num(s.avg_fps)}</td></tr>`).join("");
  document.querySelectorAll("#session-table tr[data-id]").forEach(tr =>
    tr.addEventListener("click", () => loadDetail(tr.dataset.id, tr)));
}

// ---------- B5-3. 세션 상세 · 회차 카드 ----------
async function loadDetail(id, row) {
  document.querySelectorAll("#session-table tr").forEach(tr => tr.classList.remove("selected"));
  row.classList.add("selected");
  const s = await api(`/api/sessions/${id}/`);
  currentReps = s.reps;
  currentAction = s.action;
  $("detail-info").textContent = `세션 #${s.id} · ${actions[s.action] ?? s.action} · ${s.server}`;
  await renderReps();
}

async function renderReps() {
  const ngOnly = $("ng-only").checked;
  const reps = currentReps.filter(r => !ngOnly || r.judge !== "OK");  // NG + CHECK
  const box = $("rep-cards");
  if (!reps.length) {
    box.innerHTML = `<p class="muted">${ngOnly ? "NG 회차가 없습니다." : "회차가 없습니다."}</p>`;
    return;
  }
  const ref = await loadReference(currentAction);
  box.innerHTML = "";
  reps.forEach(r => box.appendChild(repCard(r, ref)));
}

// 회차 카드 1개: 내 자세(대표 프레임 + 관절) | 기준 자세(같은 시점 최저점) + 판정 정보
function repCard(r, ref) {
  const card = document.createElement("div");
  card.className = `rep-card ${r.judge}`;
  card.innerHTML = `
    <div class="pair">
      <div><div class="shot">${r.keyframe ? `<img src="${r.keyframe}"><canvas></canvas>` : ""}</div>
        <p class="cap">내 자세 (가장 낮게 내려간 순간)</p></div>
      <div><canvas class="ref"></canvas><p class="cap">기준 자세 (VICON · ${VIEW_LABEL[r.view] ?? r.view})</p></div>
    </div>
    <div class="info">
      <span>${r.rep_no}회 (${r.start_s}~${r.end_s}s)</span><b class="${r.judge}">${r.judge}</b>
      <span>유사도 ${r.score}점</span><span>인식 ${actions[r.recognized] ?? r.recognized}</span>
      <span>깊이 ${r.metrics.depth} · 무릎 ${r.metrics.knee_min}° · 고관절 ${r.metrics.hip_min}°${r.metrics.frame_loss ? ` · 프레임 손실 ${Math.round(r.metrics.frame_loss * 100)}%` : ""}</span>
      <span class="why">${r.reasons.join(" · ")}</span>
    </div>`;
  const img = card.querySelector(".shot img");
  if (img) img.onload = () => drawKeypoints(card.querySelector(".shot canvas"), r.keypoints);
  requestAnimationFrame(() => drawReference(card.querySelector("canvas.ref"), ref, r.view));
  return card;
}

// 대표 프레임 위에 관절 그리기 (keypoints = [[x(0~1), y(0~1), conf] × 17])
function drawKeypoints(canvas, kps) {
  canvas.width = canvas.clientWidth;
  canvas.height = canvas.clientHeight;
  if (!kps) return;
  const pts = kps.map(([x, y, c]) => (c >= CONF_MIN ? [x * canvas.width, y * canvas.height] : null));
  drawSkeleton(canvas.getContext("2d"), pts, "#38bdf8");
}

// ---------- 기준 자세: 기준 JSON의 해당 시점에서 가장 낮게 내려간 프레임 ----------
async function loadReference(actionId) {
  refCache[actionId] ??= await api(`/api/references/${actionId}/`);
  return refCache[actionId];
}

function legHeight(frame) {
  const h = [[11, 15], [12, 16]].filter(([a, b]) => frame[a] && frame[b]).map(([a, b]) => frame[b][1] - frame[a][1]);
  return h.length ? h.reduce((x, y) => x + y) / h.length : Infinity;
}

function lowestFrame(frames) {
  return frames.reduce((best, f) => (legHeight(f) < legHeight(best) ? f : best), frames[0]);
}

function drawReference(canvas, ref, view) {
  canvas.width = canvas.clientWidth;
  canvas.height = canvas.clientHeight;
  const frame = lowestFrame(ref.views[view] ?? ref.views.front);
  const valid = frame.filter(Boolean);
  const xs = valid.map(p => p[0]), ys = valid.map(p => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const s = 0.8 * Math.min(canvas.width / (x1 - x0 || 1), canvas.height / (y1 - y0 || 1));
  const ox = (canvas.width - (x1 - x0) * s) / 2, oy = (canvas.height - (y1 - y0) * s) / 2;
  const pts = frame.map(p => (p ? [ox + (p[0] - x0) * s, oy + (p[1] - y0) * s] : null));
  drawSkeleton(canvas.getContext("2d"), pts, "#4ade80");
}

// 뼈대 선 + 관절 점
function drawSkeleton(ctx, pts, color) {
  ctx.strokeStyle = color;
  ctx.lineWidth = 3;
  BONES.filter(([a, b]) => pts[a] && pts[b]).forEach(([a, b]) => {
    ctx.beginPath();
    ctx.moveTo(...pts[a]);
    ctx.lineTo(...pts[b]);
    ctx.stroke();
  });
  ctx.fillStyle = "#f472b6";
  pts.forEach((p, i) => {
    if (i < 5 || !p) return;
    ctx.beginPath();
    ctx.arc(p[0], p[1], 4, 0, Math.PI * 2);
    ctx.fill();
  });
}

// ---------- 화면 시작 ----------
async function init() {
  const list = await api("/api/actions/");
  actions = Object.fromEntries(list.map(a => [a.id, a.label]));
  $("ng-only").addEventListener("change", renderReps);
  await Promise.all([loadStats(), loadHistory()]);
}

init();
