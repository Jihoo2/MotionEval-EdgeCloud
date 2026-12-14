// 화면1 동작 분석 — 버튼별 함수
import { initScene, playReference } from "./three_view.js";

const actionSelect = document.getElementById("action-select");
const refInfo = document.getElementById("ref-info");

// API 요청 공통 (JSON 반환, 실패 시 에러)
async function getJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url} → ${res.status}`);
  return res.json();
}

// B2-1. 동작 목록 불러오기
async function loadActions() {
  const actions = await getJson("/api/actions/");
  actionSelect.innerHTML = actions.map(a => `<option value="${a.id}">${a.label}</option>`).join("");
}

// B2-2. 선택한 동작의 기준 JSON 불러와 재생
async function loadReference() {
  try {
    const ref = await getJson(`/api/references/${actionSelect.value}/`);
    refInfo.textContent = `${ref.glb} · ${ref.n_frames}프레임 · ${ref.fps}fps`;
    playReference(ref);
  } catch (e) {
    refInfo.textContent = "기준 동작 파일 없음";
    console.error(e);
  }
}

// 화면 시작
async function init() {
  initScene(document.getElementById("ref-view"));
  await loadActions();
  actionSelect.addEventListener("change", loadReference);
  await loadReference();
}

init();
