import { PARTS_DATA, CAMERA_PRESETS } from "./parts-data.js";
import { sliderToAnimTime } from "./explode.js";
import { createSceneController } from "./scene.js";

const GLB_URL = "./assets/fortigate_200g.glb";

const $ = (id) => document.getElementById(id);
const canvas = $("scene-canvas");
const hotspotsLayer = $("hotspots-layer");
const loadingOverlay = $("loading-overlay");
const progressFill = $("progress-fill");
const progressText = $("progress-text");
const sidebar = $("sidebar");
const partsListEl = $("parts-list");
const explodeSlider = $("explode-slider");
const explodeValue = $("explode-value");
const galleryModal = $("gallery-modal");

let selectedId = null;
let showLabels = true;
let is201g = false;
const hiddenParts = new Set(["SSD_480GB"]);

const sceneCtrl = createSceneController(canvas, {
  onProgress: (pct) => {
    const p = Math.min(100, Math.round(pct));
    progressFill.style.width = `${p}%`;
    progressText.textContent = `${p} %`;
  },
  onLoaded: () => {
    loadingOverlay.classList.add("done");
    renderPartsList();
    updateHotspots();
  },
  onSelectPart: (id) => selectPart(id),
});

function renderPartsList() {
  partsListEl.innerHTML = "";
  for (const p of PARTS_DATA) {
    if (p.optional201g && !is201g) continue;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "part-item" + (selectedId === p.id ? " active" : "") + (hiddenParts.has(p.id) ? " is-hidden" : "");
    btn.innerHTML = `<span class="part-num">${p.num}</span><div class="part-meta"><div class="part-name">${p.title}</div><div class="part-sub">${p.short}</div></div>`;
    btn.addEventListener("click", () => selectPart(p.id));
    partsListEl.appendChild(btn);
  }
}

function selectPart(id) {
  selectedId = id;
  sceneCtrl.selectPart(id);
  const p = PARTS_DATA.find((x) => x.id === id);
  if (p) {
    $("detail-index").textContent = p.num;
    $("detail-category").textContent = p.category;
    $("detail-source").textContent = p.source;
    $("detail-title").textContent = p.title;
    $("detail-desc").textContent = p.desc;
    $("detail-specs").innerHTML = p.specs.map((s) => `<li>${s}</li>`).join("");
    $("detail-actions").classList.remove("hidden");
    $("btn-toggle-part").textContent = hiddenParts.has(id) ? "Zobrazit díl" : "Skrýt díl";
  }
  renderPartsList();
}

const hotspotEls = new Map();

function updateHotspots() {
  if (!showLabels) {
    hotspotsLayer.style.display = "none";
    requestAnimationFrame(updateHotspots);
    return;
  }
  hotspotsLayer.style.display = "block";
  const activeParts = PARTS_DATA.filter((p) => !p.optional201g || is201g);
  const pts = sceneCtrl.getHotspotScreenPositions(activeParts);
  const seen = new Set();
  for (const pt of pts) {
    seen.add(pt.id);
    let b = hotspotEls.get(pt.id);
    if (!b) {
      b = document.createElement("button");
      b.type = "button";
      b.textContent = pt.num;
      b.addEventListener("click", () => selectPart(pt.id));
      hotspotEls.set(pt.id, b);
      hotspotsLayer.appendChild(b);
    }
    b.style.display = "flex";
    b.className = "hotspot" + (pt.id === selectedId ? " active" : "");
    b.style.left = `${Math.round(pt.x)}px`;
    b.style.top = `${Math.round(pt.y)}px`;
  }
  for (const [id, el] of hotspotEls.entries()) {
    if (!seen.has(id)) el.style.display = "none";
  }
  requestAnimationFrame(updateHotspots);
}

function setExplode(pct) {
  explodeSlider.value = pct;
  explodeValue.textContent = `${Math.round(pct)} %`;
  sceneCtrl.setExplodeTime(sliderToAnimTime(pct));
}

explodeSlider.addEventListener("input", () => setExplode(Number(explodeSlider.value)));
$("btn-assembled").addEventListener("click", () => setExplode(0));
$("btn-exploded").addEventListener("click", () => setExplode(100));

$("btn-labels").addEventListener("click", (e) => {
  showLabels = !showLabels;
  e.currentTarget.classList.toggle("active", showLabels);
});
$("btn-autorotate").addEventListener("click", (e) => {
  const on = !e.currentTarget.classList.contains("active");
  e.currentTarget.classList.toggle("active", on);
  sceneCtrl.setAutoRotate(on);
});
$("btn-reset").addEventListener("click", () => {
  setExplode(0);
  selectPart(null);
  $("detail-actions").classList.add("hidden");
  const iso = CAMERA_PRESETS.iso;
  sceneCtrl.flyTo(iso.pos, iso.target);
});

for (const btn of document.querySelectorAll("[data-cam]")) {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-cam]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const c = CAMERA_PRESETS[btn.dataset.cam];
    if (c) sceneCtrl.flyTo(c.pos, c.target);
  });
}

for (const btn of document.querySelectorAll("[data-quality]")) {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-quality]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    sceneCtrl.setQuality(btn.dataset.quality);
  });
}

$("btn-variant").addEventListener("click", (e) => {
  is201g = !is201g;
  e.currentTarget.textContent = is201g ? "FG-201G" : "FG-200G";
  e.currentTarget.classList.toggle("active", is201g);
  if (is201g) hiddenParts.delete("SSD_480GB");
  else hiddenParts.add("SSD_480GB");
  sceneCtrl.setPartVisible("SSD_480GB", is201g);
  renderPartsList();
});

$("btn-focus-part").addEventListener("click", () => {
  if (selectedId) sceneCtrl.focusPart(selectedId);
});
$("btn-toggle-part").addEventListener("click", () => {
  if (!selectedId) return;
  const hide = !hiddenParts.has(selectedId);
  if (hide) hiddenParts.add(selectedId);
  else hiddenParts.delete(selectedId);
  sceneCtrl.setPartVisible(selectedId, !hide);
  $("btn-toggle-part").textContent = hide ? "Zobrazit díl" : "Skrýt díl";
  renderPartsList();
});
$("btn-show-all").addEventListener("click", () => {
  for (const p of PARTS_DATA) {
    if (p.optional201g && !is201g) continue;
    hiddenParts.delete(p.id);
    sceneCtrl.setPartVisible(p.id, true);
  }
  renderPartsList();
});

function toggleSidebar(force) {
  const collapsed = typeof force === "boolean" ? !force : !sidebar.classList.contains("collapsed");
  sidebar.classList.toggle("collapsed", collapsed);
  sceneCtrl.setSidebarOpen(!collapsed);
}
if (window.innerWidth <= 900) sidebar.classList.add("collapsed");
$("btn-sidebar-toggle").addEventListener("click", () => toggleSidebar());
$("btn-sidebar-close").addEventListener("click", () => toggleSidebar(false));

function closeGallery() {
  galleryModal.querySelector("video")?.pause();
  galleryModal.classList.add("hidden");
}

// Gallery modal
$("btn-gallery").addEventListener("click", () => galleryModal.classList.remove("hidden"));
$("btn-gallery-close").addEventListener("click", closeGallery);
$("gallery-backdrop").addEventListener("click", closeGallery);
window.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !galleryModal.classList.contains("hidden")) closeGallery();
});
for (const btn of document.querySelectorAll(".tab-btn")) {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.querySelector(`[data-panel="${btn.dataset.tab}"]`)?.classList.add("active");
  });
}

sceneCtrl.loadModel(GLB_URL, PARTS_DATA.map((p) => p.id));
