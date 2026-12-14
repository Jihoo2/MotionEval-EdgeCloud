// 기준 동작(VICON) 3D 스켈레톤 재생 — Three.js
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

// COCO 17점 뼈대 연결 (얼굴은 nose만 사용)
const BONES = [
  [0, 5], [0, 6], [5, 6], [5, 7], [7, 9], [6, 8], [8, 10],
  [5, 11], [6, 12], [11, 12], [11, 13], [13, 15], [12, 14], [14, 16],
];
const LEFT = new Set([5, 7, 9, 11, 13, 15]);

let scene, camera, renderer, controls, lines, joints, current = null;
const clock = new THREE.Clock();

// 장면·카메라·바닥 만들기
export function initScene(container) {
  scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0f172a);
  camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
  camera.position.set(2.2, 1.4, 3.2);
  renderer = new THREE.WebGLRenderer({ antialias: true });
  container.appendChild(renderer.domElement);
  controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 0.9, 0);
  scene.add(new THREE.GridHelper(4, 16, 0x334155, 0x1e293b));
  buildSkeleton();
  fitToContainer(container);
  new ResizeObserver(() => fitToContainer(container)).observe(container);
  renderer.setAnimationLoop(renderLoop);
}

// 뼈대 선과 관절 구 만들기
function buildSkeleton() {
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array(BONES.length * 6), 3));
  lines = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0x38bdf8 }));
  scene.add(lines);
  joints = Array.from({ length: 17 }, (_, i) => {
    const color = LEFT.has(i) ? 0x4ade80 : 0xf472b6;
    const m = new THREE.Mesh(new THREE.SphereGeometry(0.03), new THREE.MeshBasicMaterial({ color }));
    m.visible = false;  // 기준 동작을 불러오기 전에는 숨김
    scene.add(m);
    return m;
  });
}

// 컨테이너 크기에 맞춰 렌더러 크기 조정
function fitToContainer(container) {
  const w = container.clientWidth, h = container.clientHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}

// 기준 동작 재생 시작 (B2)
export function playReference(ref) {
  current = ref;
  clock.start();
}

// 한 프레임 관절 좌표를 장면에 반영
function updatePose(frame) {
  frame.forEach((p, i) => {
    joints[i].visible = p !== null;
    if (p) joints[i].position.set(p[0], p[1], p[2]);
  });
  const pos = lines.geometry.attributes.position;
  BONES.forEach(([a, b], k) => {
    const pa = frame[a] ?? frame[b] ?? [0, 0, 0];
    const pb = frame[b] ?? pa;
    pos.setXYZ(k * 2, ...pa);
    pos.setXYZ(k * 2 + 1, ...pb);
  });
  pos.needsUpdate = true;
}

// 매 화면 갱신마다 현재 시각의 프레임 그리기 (반복 재생)
function renderLoop() {
  if (current) {
    const idx = Math.floor(clock.getElapsedTime() * current.fps) % current.n_frames;
    updatePose(current.frames3d[idx]);
  }
  controls.update();
  renderer.render(scene, camera);
}
