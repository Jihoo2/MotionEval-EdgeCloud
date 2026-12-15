// 화면1 동작 분석 — 버튼별 함수 (B1 서버 선택 · B2 동작 선택 · B3 분석 시작 · B4 중지)
import { initScene, playReference } from "./three_view.js";
import { hideCountdown, showCountdown, showFrame, showMessage } from "./live_view.js";

const $ = id => document.getElementById(id);
const POLL_GAP_MS = 15;  // 응답을 받자마자 다음 요청 (사이 간격만 조금)
const COUNTDOWN_S = 10;  // [분석 시작] 후 자리로 이동할 시간(초). 이 동안은 영상을 분석하지 않음
let servers = [], actions = [], session = null, counting = false, countdownCancel = false;

// API 요청 공통 (JSON 반환, 실패 시 에러)
async function api(url, method = "GET", body = null) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : null,
  });
  if (!res.ok) throw new Error(`${url} → ${res.status}`);
  return res.status === 204 ? null : res.json();
}

// ---------- B1. 추론 서버 선택 ----------
async function loadServers() {
  servers = await api("/api/servers/");
  $("server-select").innerHTML = servers.map(s => `<option value="${s.name}">${s.name}</option>`).join("");
  const saved = localStorage.getItem("server");
  if (servers.some(s => s.name === saved)) $("server-select").value = saved;
}

function serverUrl() {
  return servers.find(s => s.name === $("server-select").value).url;
}

async function checkServer() {
  localStorage.setItem("server", $("server-select").value);
  const st = $("server-state");
  try {
    const h = await api(`${serverUrl()}/health`);
    st.textContent = h.ready ? `연결됨 · ${h.model ?? ""}` : "준비 중";
    st.className = `state ${h.ready ? "ok" : "bad"}`;
    $("start-btn").disabled = !h.ready || session !== null || counting;
  } catch {
    st.textContent = "연결 안 됨";
    st.className = "state bad";
    $("start-btn").disabled = true;
  }
}

// ---------- B2. 동작 선택 · 기준 재생 ----------
async function loadActions() {
  actions = await api("/api/actions/");
  $("action-select").innerHTML = actions.map(a => `<option value="${a.id}">${a.label}</option>`).join("");
}

async function loadReference() {
  try {
    const ref = await api(`/api/references/${$("action-select").value}/`);
    $("ref-info").textContent = `${ref.glb} · ${ref.n_frames}프레임 · ${ref.fps}fps`;
    playReference(ref);
  } catch (e) {
    $("ref-info").textContent = "기준 동작 파일 없음";
    console.error(e);
  }
}

// ---------- IP Webcam 주소 (IP·포트만 고치기, 브라우저에 기억) ----------
function cameraUrl() {
  const ip = $("cam-ip").value.trim(), port = $("cam-port").value.trim() || "8080";
  if (!/^\d{1,3}(\.\d{1,3}){3}$/.test(ip) || !/^\d{1,5}$/.test(port)) return null;
  localStorage.setItem("cam", `${ip}:${port}`);
  return `http://${ip}:${port}/video`;
}

function restoreCamera() {
  const [ip, port] = (localStorage.getItem("cam") || "").split(":");
  if (ip) $("cam-ip").value = ip;
  if (port) $("cam-port").value = port;
}

// ---------- B3. 분석 시작 ----------
// 짧은 신호음 (자리로 이동하는 동안 화면을 못 봐도 카운트를 알 수 있게)
function beep(freq = 660, ms = 150) {
  try {
    const ctx = beep.ctx ??= new AudioContext();
    const osc = ctx.createOscillator(), gain = ctx.createGain();
    osc.frequency.value = freq;
    gain.gain.value = 0.2;
    osc.connect(gain).connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + ms / 1000);
  } catch { /* 소리를 못 내도 카운트는 계속 */ }
}

// 카운트다운: 자리로 이동하는 동안(카메라 앞을 지나가는 장면)은 분석하지 않는다 → 서 있는 기준이 부풀지 않음
// [중지]를 누르면 취소되고 false를 반환
async function countdown(sec, cam) {
  counting = true;
  countdownCancel = false;
  for (let s = sec; s > 0 && !countdownCancel; s--) {
    showCountdown(cam, s);  // 내 모습(카메라 원본)을 보면서 자리 잡기
    beep(s <= 3 ? 880 : 660);
    await new Promise(r => setTimeout(r, 1000));
  }
  hideCountdown();
  counting = false;
  if (!countdownCancel) beep(1320, 400);
  return !countdownCancel;
}

async function startSession() {
  const cam = cameraUrl();
  if (!cam) return alert("IP Webcam 주소를 확인하세요 (예: 192.168.0.10 / 8080)");
  const action = $("action-select").value;
  resetPanel();
  setRunning(true);
  if (!(await countdown(COUNTDOWN_S, cam))) {
    setRunning(false);
    showMessage("분석을 취소했습니다");
    return checkServer();
  }
  try {
    session = await api("/api/sessions/", "POST", { server: $("server-select").value, action, camera_url: cam });
    await api(`${serverUrl()}/sessions/${session.id}/start`, "POST", { action });
  } catch (e) {
    if (session) await stopSession();
    else setRunning(false);
    return alert(`분석을 시작하지 못했습니다: ${e.message}`);
  }
  showMessage("영상 기다리는 중 (캡처 에이전트가 켜져 있는지 확인)");
  setRunning(true);
  $("live-info").textContent = `세션 #${session.id} · ${session.server}`;
  pollLoop(session.id);
}

// 최신 결과를 계속 가져오기: 응답을 받으면 바로 다음 요청 (고정 간격 폴링보다 지연이 적음)
async function pollLoop(sid) {
  let lastSeq = -1;
  while (session && session.id === sid) {
    try {
      const latest = await api(`${serverUrl()}/sessions/${sid}/latest`);
      if (latest.seq !== lastSeq) {
        lastSeq = latest.seq;
        showFrame(latest);
        updatePanel(latest);
      }
    } catch (e) {
      console.error(e);
    }
    await new Promise(r => setTimeout(r, POLL_GAP_MS));
  }
}

function actionLabel(id) {
  return actions.find(a => a.id === id)?.label ?? id;
}

let lastRepNo = 0;

// 새 분석 시작 시 결과 패널·회차 기록 비우기
function resetPanel() {
  lastRepNo = 0;
  $("rep-log").innerHTML = "";
  ["r-action", "r-score", "r-judge", "r-reps", "r-fps", "r-infer", "r-latency"].forEach(id => $(id).textContent = "-");
  $("r-judge").className = "";
  $("r-reasons").textContent = "";
}

// 회차가 끝날 때마다: 기록 한 줄 추가 + 영상 위에 OK/NG 잠깐 표시
function onNewRep(rep) {
  const li = document.createElement("li");
  li.innerHTML = `<span>${rep.rep_no}회</span><b class="${rep.judge}">${rep.judge}</b>` +
    `<span>${rep.score}점</span><span class="why">${rep.reasons.join(" · ") || "-"}</span>`;
  $("rep-log").prepend(li);
  const flash = $("flash");
  flash.textContent = rep.judge;
  flash.className = `flash ${rep.judge} show`;
  setTimeout(() => flash.classList.remove("show"), 900);
}

function updatePanel(latest) {
  const rep = latest.last_rep;
  if (rep && rep.rep_no !== lastRepNo) {
    lastRepNo = rep.rep_no;
    onNewRep(rep);
  }
  $("r-reps").textContent = latest.rep_count;
  $("r-fps").textContent = latest.fps || "-";
  $("r-infer").textContent = latest.infer_ms != null ? `${latest.infer_ms}ms` : "-";
  $("r-latency").textContent = latest.latency_ms != null ? `${latest.latency_ms}ms` : "-";
  if (!rep) return;
  $("r-action").textContent = actionLabel(rep.recognized);
  $("r-score").textContent = `${rep.score}점`;
  $("r-judge").textContent = rep.judge;
  $("r-judge").className = { OK: "ok-text", NG: "ng-text", CHECK: "check-text" }[rep.judge];
  $("r-reasons").textContent = rep.reasons.join(" · ");
}

// ---------- B4. 중지 · 저장 · LED ----------
async function stopSession() {
  if (!session) { countdownCancel = true; return; }  // 카운트다운 중이면 취소만
  const sid = session.id;
  session = null;  // pollLoop 멈춤
  setRunning(false);
  $("start-btn").disabled = true;  // 저장이 끝날 때까지 새 분석 막기
  showMessage("저장 중...");
  try {
    await api(`/api/sessions/${sid}/stop/`, "POST");
    const done = await waitDone(sid);
    showMessage(!done ? "저장이 늦어지고 있습니다 (Celery Worker가 켜져 있는지 확인)"
      : done.status === "FAILED" ? `저장 실패 · 세션 #${sid} (Celery 터미널 확인)`
      : `저장 완료 · 세션 #${sid} · ${done.rep_count ?? 0}회 중 OK ${done.ok_count ?? 0}회`);
  } catch (e) {
    showMessage(`중지 실패: ${e.message}`);
  }
  $("live-info").textContent = "";
  checkServer();
}

// 저장이 끝날 때까지(DONE 또는 FAILED) 세션 상태 확인 (최대 15초)
async function waitDone(sid) {
  for (let i = 0; i < 30; i++) {
    const s = await api(`/api/sessions/${sid}/`);
    if (s.status === "DONE" || s.status === "FAILED") return s;
    await new Promise(r => setTimeout(r, 500));
  }
  return null;
}

// 실행 중에는 설정을 못 바꾸게 잠금
function setRunning(on) {
  ["server-select", "action-select", "cam-ip", "cam-port"].forEach(id => $(id).disabled = on);
  $("start-btn").disabled = on;
  $("stop-btn").disabled = !on;
}

// ---------- 화면 시작 ----------
async function init() {
  initScene($("ref-view"));
  showMessage("[분석 시작]을 누르면 분석한 영상이 나옵니다");
  restoreCamera();
  await Promise.all([loadServers(), loadActions()]);
  $("server-select").addEventListener("change", checkServer);
  $("action-select").addEventListener("change", loadReference);
  $("start-btn").addEventListener("click", startSession);
  $("stop-btn").addEventListener("click", stopSession);
  await Promise.all([checkServer(), loadReference()]);
  setInterval(() => { if (!session && !counting) checkServer(); }, 3000);  // 서버를 나중에 켜도 자동으로 연결 표시
}

init();
