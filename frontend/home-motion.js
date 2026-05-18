import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.183.2/build/three.module.js";
import { animate, stagger } from "https://cdn.jsdelivr.net/npm/motion@12.38.0/+esm";

const canvas = document.getElementById("briefScene");
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function createCursorFloat(canvasElement) {
  const target = canvasElement.closest(".brief-head") || canvasElement;
  const pointer = {
    x: 0,
    y: 0,
    targetX: 0,
    targetY: 0,
    active: false,
  };

  function setPointer(event) {
    const bounds = target.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return;
    pointer.targetX = ((event.clientX - bounds.left) / bounds.width - 0.5) * 2;
    pointer.targetY = ((event.clientY - bounds.top) / bounds.height - 0.5) * 2;
    pointer.active = true;
  }

  function resetPointer() {
    pointer.targetX = 0;
    pointer.targetY = 0;
    pointer.active = false;
  }

  target.addEventListener("pointermove", setPointer, { passive: true });
  target.addEventListener("pointerleave", resetPointer);
  window.addEventListener("blur", resetPointer);

  return pointer;
}

function runInterfaceMotion() {
  if (reduceMotion) return;
  animate(".brief-copy", { opacity: [0, 1], y: [18, 0] }, { duration: 0.55, easing: "ease-out" });
  animate(".tools", { opacity: [0, 1], y: [14, 0] }, { duration: 0.55, delay: 0.08, easing: "ease-out" });
  animate(".nav-tabs button", { opacity: [0, 1], y: [-8, 0] }, { duration: 0.35, delay: stagger(0.025), easing: "ease-out" });
}

function animateNewsItems() {
  const items = document.querySelectorAll(".news-item");
  if (!items.length) return;
  items.forEach((item) => {
    item.style.opacity = "1";
    item.style.transform = "translateY(0)";
  });
}

if (canvas) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
  camera.position.set(0, 0, 16);

  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.8));

  const group = new THREE.Group();
  scene.add(group);
  const cursor = createCursorFloat(canvas);

  const gridMaterial = new THREE.LineBasicMaterial({ color: 0xb8893d, transparent: true, opacity: 0.18 });
  const gridPositions = [];
  for (let x = -6; x <= 6; x += 1) {
    gridPositions.push(x, -3.2, -2, x, 3.2, -2);
  }
  for (let y = -3; y <= 3; y += 1) {
    gridPositions.push(-6.4, y, -2, 6.4, y, -2);
  }
  const gridGeometry = new THREE.BufferGeometry();
  gridGeometry.setAttribute("position", new THREE.Float32BufferAttribute(gridPositions, 3));
  const grid = new THREE.LineSegments(gridGeometry, gridMaterial);
  group.add(grid);

  const candleGroup = new THREE.Group();
  const upMaterial = new THREE.MeshBasicMaterial({ color: 0x2fb698, transparent: true, opacity: 0.72 });
  const downMaterial = new THREE.MeshBasicMaterial({ color: 0xb74b3f, transparent: true, opacity: 0.66 });
  const wickMaterial = new THREE.LineBasicMaterial({ color: 0xfff0cf, transparent: true, opacity: 0.42 });

  for (let i = 0; i < 28; i += 1) {
    const x = -5.6 + i * 0.42;
    const height = 0.28 + Math.abs(Math.sin(i * 0.72)) * 1.1;
    const y = -1.6 + Math.sin(i * 0.48) * 1.25;
    const isUp = i % 3 !== 0;
    const candle = new THREE.Mesh(new THREE.BoxGeometry(0.08, height, 0.08), isUp ? upMaterial : downMaterial);
    candle.position.set(x, y, 0);
    candle.userData.phase = i * 0.21;
    candleGroup.add(candle);

    const wickGeometry = new THREE.BufferGeometry();
    wickGeometry.setAttribute("position", new THREE.Float32BufferAttribute([x, y - height * 0.76, 0, x, y + height * 0.76, 0], 3));
    candleGroup.add(new THREE.Line(wickGeometry, wickMaterial));
  }

  group.add(candleGroup);

  const curvePoints = [];
  for (let i = 0; i < 90; i += 1) {
    const t = i / 89;
    curvePoints.push(new THREE.Vector3(-5.9 + t * 11.8, Math.sin(t * Math.PI * 4) * 0.7 + t * 1.2 - 0.8, 0.3));
  }
  const curve = new THREE.CatmullRomCurve3(curvePoints);
  const curveGeometry = new THREE.BufferGeometry().setFromPoints(curve.getPoints(180));
  const curveMaterial = new THREE.LineBasicMaterial({ color: 0xffd58d, transparent: true, opacity: 0.8 });
  const marketLine = new THREE.Line(curveGeometry, curveMaterial);
  group.add(marketLine);

  const dots = [];
  const dotGeometry = new THREE.SphereGeometry(0.035, 10, 10);
  const dotMaterial = new THREE.MeshBasicMaterial({ color: 0xfff0cf, transparent: true, opacity: 0.62 });
  for (let i = 0; i < 42; i += 1) {
    const dot = new THREE.Mesh(dotGeometry, dotMaterial);
    dot.position.set((Math.random() - 0.5) * 12, (Math.random() - 0.5) * 6, (Math.random() - 0.5) * 2);
    dot.userData.phase = Math.random() * Math.PI * 2;
    dot.userData.baseX = dot.position.x;
    dot.userData.baseY = dot.position.y;
    dot.userData.parallax = 0.16 + Math.random() * 0.2;
    dots.push(dot);
    group.add(dot);
  }

  const basePosition = new THREE.Vector3(0.6, 0.1, 0);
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

      const idleY = Math.sin(time * 0.00022) * 0.09;
      const idleX = Math.sin(time * 0.00018) * 0.035;
      group.position.x = basePosition.x + cursor.x * 0.68;
      group.position.y = basePosition.y - cursor.y * 0.36 + Math.sin(time * 0.00055) * 0.035;
      group.rotation.y = idleY + cursor.x * 0.18;
      group.rotation.x = idleX - cursor.y * 0.085;
      candleGroup.position.x = cursor.x * 0.16;
      candleGroup.position.y = -cursor.y * 0.08;
      grid.position.x = -cursor.x * 0.1;
      grid.position.y = cursor.y * 0.06;
      candleGroup.children.forEach((item) => {
        if (item.isMesh) {
          item.scale.y = 1 + Math.sin(time * 0.0012 + item.userData.phase) * 0.08;
        }
      });
      marketLine.position.x = cursor.x * 0.08;
      marketLine.position.y = Math.sin(time * 0.001) * 0.05 - cursor.y * 0.05;
      dots.forEach((dot) => {
        dot.position.x = dot.userData.baseX + cursor.x * dot.userData.parallax;
        dot.position.y = dot.userData.baseY + Math.sin(time * 0.001 + dot.userData.phase) * 0.05 - cursor.y * dot.userData.parallax * 0.42;
      });
    }
    renderer.render(scene, camera);
    requestAnimationFrame(render);
  }

  render(0);
}

runInterfaceMotion();

const list = document.getElementById("newsList");
if (list) {
  const observer = new MutationObserver(() => animateNewsItems());
  observer.observe(list, { childList: true });
  window.setTimeout(animateNewsItems, 1200);
}
