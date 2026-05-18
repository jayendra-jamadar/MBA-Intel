import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.183.2/build/three.module.js";
import { animate, stagger } from "https://cdn.jsdelivr.net/npm/motion@12.38.0/+esm";

let renderer;
let animationFrame;

function createCursorFloat(canvasElement) {
  const target = canvasElement.closest(".art-hero") || canvasElement;
  const pointer = {
    x: 0,
    y: 0,
    targetX: 0,
    targetY: 0,
  };

  function setPointer(event) {
    const bounds = target.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return;
    pointer.targetX = ((event.clientX - bounds.left) / bounds.width - 0.5) * 2;
    pointer.targetY = ((event.clientY - bounds.top) / bounds.height - 0.5) * 2;
  }

  function resetPointer() {
    pointer.targetX = 0;
    pointer.targetY = 0;
  }

  target.addEventListener("pointermove", setPointer, { passive: true });
  target.addEventListener("pointerleave", resetPointer);
  window.addEventListener("blur", resetPointer);

  return {
    pointer,
    cleanup() {
      target.removeEventListener("pointermove", setPointer);
      target.removeEventListener("pointerleave", resetPointer);
      window.removeEventListener("blur", resetPointer);
    },
  };
}

function initScene() {
  const canvas = document.getElementById("strategyScene");
  if (!canvas) return;

  if (animationFrame) cancelAnimationFrame(animationFrame);
  if (renderer) renderer.dispose();
  if (window.__mbaintelStrategyCursorCleanup) window.__mbaintelStrategyCursorCleanup();

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
  camera.position.set(0, 0, 16);

  renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.8));

  const group = new THREE.Group();
  scene.add(group);
  const cursorFloat = createCursorFloat(canvas);
  const cursor = cursorFloat.pointer;
  window.__mbaintelStrategyCursorCleanup = cursorFloat.cleanup;

  const gridMaterial = new THREE.LineBasicMaterial({ color: 0xb8893d, transparent: true, opacity: 0.16 });
  const gridPositions = [];
  for (let x = -6; x <= 6; x += 1) gridPositions.push(x, -3.2, -2, x, 3.2, -2);
  for (let y = -3; y <= 3; y += 1) gridPositions.push(-6.4, y, -2, 6.4, y, -2);
  const gridGeometry = new THREE.BufferGeometry();
  gridGeometry.setAttribute("position", new THREE.Float32BufferAttribute(gridPositions, 3));
  const grid = new THREE.LineSegments(gridGeometry, gridMaterial);
  group.add(grid);

  const upMaterial = new THREE.MeshBasicMaterial({ color: 0x2fb698, transparent: true, opacity: 0.64 });
  const downMaterial = new THREE.MeshBasicMaterial({ color: 0xb74b3f, transparent: true, opacity: 0.58 });
  const wickMaterial = new THREE.LineBasicMaterial({ color: 0xfff0cf, transparent: true, opacity: 0.34 });
  const candleGroup = new THREE.Group();
  const bars = [];
  for (let i = 0; i < 34; i += 1) {
    const height = 0.22 + Math.abs(Math.cos(i * 0.51)) * 1.05;
    const bar = new THREE.Mesh(new THREE.BoxGeometry(0.075, height, 0.075), i % 4 === 0 ? downMaterial : upMaterial);
    bar.position.set(-5.8 + i * 0.36, -1.35 + Math.sin(i * 0.34) * 0.95, 0);
    bar.userData.phase = i * 0.2;
    bars.push(bar);
    candleGroup.add(bar);

    const wickGeometry = new THREE.BufferGeometry();
    wickGeometry.setAttribute(
      "position",
      new THREE.Float32BufferAttribute([bar.position.x, bar.position.y - height * 0.72, 0, bar.position.x, bar.position.y + height * 0.72, 0], 3),
    );
    candleGroup.add(new THREE.Line(wickGeometry, wickMaterial));
  }
  group.add(candleGroup);

  const curvePoints = [];
  for (let i = 0; i < 90; i += 1) {
    const t = i / 89;
    curvePoints.push(new THREE.Vector3(-6 + t * 12, Math.sin(t * Math.PI * 5) * 0.45 + t * 1.4 - 0.7, 0.28));
  }
  const curveGeometry = new THREE.BufferGeometry().setFromPoints(new THREE.CatmullRomCurve3(curvePoints).getPoints(180));
  const curveMaterial = new THREE.LineBasicMaterial({ color: 0xffd58d, transparent: true, opacity: 0.72 });
  const signalLine = new THREE.Line(curveGeometry, curveMaterial);
  group.add(signalLine);

  const basePosition = new THREE.Vector3(1.1, 0.1, 0);
  group.position.copy(basePosition);

  function resize() {
    const bounds = canvas.getBoundingClientRect();
    const width = Math.max(1, Math.floor(bounds.width));
    const height = Math.max(1, Math.floor(bounds.height));
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
  }

  function render(time) {
    resize();
    if (!reduceMotion) {
      cursor.x += (cursor.targetX - cursor.x) * 0.075;
      cursor.y += (cursor.targetY - cursor.y) * 0.075;

      const idleY = Math.sin(time * 0.0002) * 0.08;
      const idleX = Math.sin(time * 0.00016) * 0.035;
      group.position.x = basePosition.x + cursor.x * 0.72;
      group.position.y = basePosition.y - cursor.y * 0.36 + Math.sin(time * 0.00055) * 0.03;
      group.rotation.y = idleY + cursor.x * 0.18;
      group.rotation.x = idleX - cursor.y * 0.085;
      candleGroup.position.x = cursor.x * 0.18;
      candleGroup.position.y = -cursor.y * 0.08;
      grid.position.x = -cursor.x * 0.1;
      grid.position.y = cursor.y * 0.06;
      bars.forEach((bar) => {
        bar.scale.y = 1 + Math.sin(time * 0.0011 + bar.userData.phase) * 0.08;
      });
      signalLine.position.x = cursor.x * 0.08;
      signalLine.position.y = Math.sin(time * 0.001) * 0.05 - cursor.y * 0.05;
    }
    renderer.render(scene, camera);
    animationFrame = requestAnimationFrame(render);
  }

  render(0);
}

window.addEventListener("mbaintel:article-rendered", initScene);
if (document.getElementById("strategyScene")) {
  initScene();
}

window.addEventListener("mbaintel:article-rendered", () => {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  animate(".art-hero-content", { opacity: [0, 1], y: [18, 0] }, { duration: 0.55, easing: "ease-out" });
  animate(".art-section", { opacity: [0, 1], y: [18, 0] }, { duration: 0.5, delay: stagger(0.025), easing: "ease-out" });
});

window.addEventListener("pagehide", () => {
  if (animationFrame) cancelAnimationFrame(animationFrame);
  if (renderer) renderer.dispose();
  if (window.__mbaintelStrategyCursorCleanup) window.__mbaintelStrategyCursorCleanup();
});
