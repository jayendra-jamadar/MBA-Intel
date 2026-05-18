import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.183.2/build/three.module.js";
import { animate } from "https://cdn.jsdelivr.net/npm/motion@12.38.0/+esm";

const loginForm = document.querySelector("#loginForm");
const registerForm = document.querySelector("#registerForm");
const showLogin = document.querySelector("#showLogin");
const showRegister = document.querySelector("#showRegister");
const message = document.querySelector("#formMessage");

function setMode(mode) {
  const register = mode === "register";
  registerForm.classList.toggle("is-hidden", !register);
  loginForm.classList.toggle("is-hidden", register);
  showRegister.classList.toggle("is-active", register);
  showLogin.classList.toggle("is-active", !register);
  message.textContent = "";
}

function formJson(form) {
  const data = new FormData(form);
  return Object.fromEntries(data.entries());
}

async function submitJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || "Authentication failed");
  return body;
}

showLogin.addEventListener("click", () => setMode("login"));
showRegister.addEventListener("click", () => setMode("register"));

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  message.textContent = "";
  try {
    const payload = formJson(loginForm);
    payload.remember = Boolean(loginForm.elements.remember.checked);
    await submitJson("/api/auth/login", payload);
    window.location.href = "/";
  } catch (error) {
    message.textContent = error.message;
  }
});

registerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  message.textContent = "";
  try {
    const payload = formJson(registerForm);
    payload.interests = Array.from(registerForm.querySelectorAll("input[name='interests']:checked")).map((item) => item.value);
    await submitJson("/api/auth/register", payload);
    window.location.href = "/";
  } catch (error) {
    message.textContent = error.message;
  }
});

animate(".auth-hero", { opacity: [0, 1], y: [16, 0] }, { duration: 0.55, easing: "ease-out" });
animate(".auth-panel", { opacity: [0, 1], y: [20, 0] }, { duration: 0.55, delay: 0.08, easing: "ease-out" });

const canvas = document.querySelector("#authScene");
if (canvas) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
  camera.position.z = 16;
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.8));
  const group = new THREE.Group();
  scene.add(group);

  const gridMaterial = new THREE.LineBasicMaterial({ color: 0xb8893d, transparent: true, opacity: 0.18 });
  const gridPositions = [];
  for (let x = -7; x <= 7; x += 1) gridPositions.push(x, -4, -2, x, 4, -2);
  for (let y = -4; y <= 4; y += 1) gridPositions.push(-7, y, -2, 7, y, -2);
  const gridGeometry = new THREE.BufferGeometry();
  gridGeometry.setAttribute("position", new THREE.Float32BufferAttribute(gridPositions, 3));
  group.add(new THREE.LineSegments(gridGeometry, gridMaterial));

  const curvePoints = [];
  for (let i = 0; i < 110; i += 1) {
    const t = i / 109;
    curvePoints.push(new THREE.Vector3(-6.4 + t * 12.8, Math.sin(t * Math.PI * 5) * 0.75 + t * 1.2 - 0.8, 0));
  }
  const curve = new THREE.CatmullRomCurve3(curvePoints);
  group.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(curve.getPoints(200)), new THREE.LineBasicMaterial({ color: 0xffd58d, transparent: true, opacity: 0.78 })));

  function resize() {
    const bounds = canvas.getBoundingClientRect();
    renderer.setSize(Math.max(1, Math.floor(bounds.width)), Math.max(1, Math.floor(bounds.height)), false);
    camera.aspect = bounds.width / Math.max(1, bounds.height);
    camera.updateProjectionMatrix();
  }

  function render(time) {
    resize();
    group.rotation.y = Math.sin(time * 0.0002) * 0.1;
    group.position.y = Math.sin(time * 0.001) * 0.05;
    renderer.render(scene, camera);
    requestAnimationFrame(render);
  }

  render(0);
}
