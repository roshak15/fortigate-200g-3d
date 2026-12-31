import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { KTX2Loader } from "three/addons/loaders/KTX2Loader.js";
import { MeshoptDecoder } from "three/addons/libs/meshopt_decoder.module.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { computePixelRatio, computeSidebarViewOffset } from "./explode.js";
import { CAMERA_PRESETS } from "./parts-data.js";

const BASIS_TRANSCODER = "https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/libs/basis/";

export function createSceneController(canvas, { onProgress, onLoaded, onSelectPart }) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const maxAnisotropy = renderer.capabilities.getMaxAnisotropy();
  let qualityId = "crisp";
  renderer.setPixelRatio(computePixelRatio(window.devicePixelRatio, qualityId));
  renderer.setSize(window.innerWidth, window.innerHeight);

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 0.85;

  const camera = new THREE.PerspectiveCamera(36, window.innerWidth / window.innerHeight, 0.01, 20);
  camera.position.set(...CAMERA_PRESETS.iso.pos);

  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.dampingFactor = 0.07;
  controls.minDistance = 0.14;
  controls.maxDistance = 1.8;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.target.set(...CAMERA_PRESETS.iso.target);

  // Studio lights (clean rim-light, zero washed-out bloom)
  scene.add(new THREE.HemisphereLight(0xdbeafe, 0x161b22, 0.5));
  const key = new THREE.DirectionalLight(0xfff7ed, 2.0);
  key.position.set(0.6, 0.9, 0.7);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.camera.near = 0.1;
  key.shadow.camera.far = 3.0;
  const s = 0.42;
  key.shadow.camera.left = -s;
  key.shadow.camera.right = s;
  key.shadow.camera.top = s;
  key.shadow.camera.bottom = -s;
  key.shadow.bias = -0.0004;
  scene.add(key);

  const rim = new THREE.DirectionalLight(0x93c5fd, 1.35);
  rim.position.set(-0.6, 0.5, -0.7);
  scene.add(rim);

  const fill = new THREE.DirectionalLight(0xe2e8f0, 0.65);
  fill.position.set(-0.7, 0.3, 0.5);
  scene.add(fill);

  // Shadow floor & polar grid
  const floor = new THREE.Mesh(new THREE.CircleGeometry(0.65, 72), new THREE.ShadowMaterial({ opacity: 0.38 }));
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor);

  const grid = new THREE.PolarGridHelper(0.45, 8, 5, 64, 0x2a3547, 0x1a2230);
  grid.position.y = 0.0005;
  scene.add(grid);

  // Non-destructive selection ring
  const ringGeo = new THREE.RingGeometry(0.032, 0.038, 48);
  const ringMat = new THREE.MeshBasicMaterial({ color: 0xef4444, side: THREE.DoubleSide, transparent: true, opacity: 0.85 });
  const selectRing = new THREE.Mesh(ringGeo, ringMat);
  selectRing.rotation.x = -Math.PI / 2;
  selectRing.visible = false;
  scene.add(selectRing);

  const partNodes = new Map();
  const partMeshes = new Map();
  const originalEmissive = new WeakMap();
  let mixer = null;
  let actions = [];
  let selectedId = null;
  let sidebarOpen = window.innerWidth > 900;
  let camGoal = null;

  function applyViewOffset() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    const offset = computeSidebarViewOffset(w, sidebarOpen, 340, 900);
    if (offset > 0) {
      camera.setViewOffset(w, h, offset, 0, w, h);
    } else {
      camera.clearViewOffset();
    }
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  applyViewOffset();

  window.addEventListener("resize", () => {
    renderer.setPixelRatio(computePixelRatio(window.devicePixelRatio, qualityId));
    renderer.setSize(window.innerWidth, window.innerHeight);
    applyViewOffset();
  });

  // Loaders: GLTFLoader + KTX2Loader + MeshoptDecoder
  const ktx2Loader = new KTX2Loader().setTranscoderPath(BASIS_TRANSCODER).detectSupport(renderer);
  const gltfLoader = new GLTFLoader();
  gltfLoader.setKTX2Loader(ktx2Loader);
  gltfLoader.setMeshoptDecoder(MeshoptDecoder);

  function tuneTextures(root) {
    root.traverse((obj) => {
      if (!obj.isMesh) return;
      obj.castShadow = true;
      obj.receiveShadow = true;
      const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      for (const m of mats) {
        if (!m) continue;
        for (const key of ["map", "normalMap", "roughnessMap", "metalnessMap", "emissiveMap"]) {
          const tex = m[key];
          if (tex && tex.isTexture) {
            tex.anisotropy = maxAnisotropy;
            tex.minFilter = THREE.LinearMipmapLinearFilter;
            tex.needsUpdate = true;
          }
        }
      }
    });
  }

  function indexParts(root, partIds) {
    const idSet = new Set(partIds);
    root.traverse((obj) => {
      if (idSet.has(obj.name)) {
        partNodes.set(obj.name, obj);
        partMeshes.set(obj.name, []);
      }
    });
    for (const [id, node] of partNodes.entries()) {
      node.traverse((child) => {
        if (child.isMesh) {
          // Assign mesh to the nearest ancestor that is a known part node
          let cur = child;
          while (cur && !idSet.has(cur.name)) cur = cur.parent;
          if (cur && cur.name === id) {
            partMeshes.get(id).push(child);
            child.userData.partId = id;
          }
        }
      });
    }
  }

  function loadModel(url, partIds) {
    gltfLoader.load(
      url,
      (gltf) => {
        const root = gltf.scene;
        tuneTextures(root);
        scene.add(root);
        indexParts(root, partIds);
        if (gltf.animations && gltf.animations.length > 0) {
          mixer = new THREE.AnimationMixer(root);
          actions = gltf.animations.map((clip) => {
            const act = mixer.clipAction(clip);
            act.play();
            act.paused = true;
            return act;
          });
          setExplodeTime(1 / 24);
        }
        // Default FG-200G (hide optional 201G SSD)
        setPartVisible("SSD_480GB", false);
        window.__qa = {
          ready: true,
          dpr: renderer.getPixelRatio(),
          maxAnisotropy,
          partCount: partNodes.size,
          animClips: actions.length,
        };
        onLoaded();
      },
      (ev) => onProgress(ev.total ? (ev.loaded / ev.total) * 100 : 50),
      (err) => console.error("GLB load error:", err)
    );
  }

  function setExplodeTime(t) {
    if (!mixer || actions.length === 0) return;
    for (const act of actions) act.time = t;
    mixer.update(0);
    if (selectedId) updateSelectRing(selectedId);
  }

  function setQuality(id) {
    qualityId = id;
    renderer.setPixelRatio(computePixelRatio(window.devicePixelRatio, qualityId));
    if (window.__qa) window.__qa.dpr = renderer.getPixelRatio();
  }

  function setSidebarOpen(open) {
    sidebarOpen = open;
    applyViewOffset();
  }

  function setPartVisible(id, visible) {
    const node = partNodes.get(id);
    if (node) node.visible = visible;
  }

  function updateSelectRing(id) {
    const node = partNodes.get(id);
    if (!node || !node.visible) {
      selectRing.visible = false;
      return;
    }
    const box = new THREE.Box3().setFromObject(node);
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const r = Math.max(0.03, Math.min(0.26, Math.max(size.x, size.z) * 0.55));
    selectRing.position.set(center.x, Math.max(0.002, box.min.y + 0.001), center.z);
    selectRing.scale.setScalar(r / 0.035);
    selectRing.visible = true;
  }

  function selectPart(id) {
    // Restore previous emissive
    if (selectedId && partMeshes.has(selectedId)) {
      for (const m of partMeshes.get(selectedId)) {
        const orig = originalEmissive.get(m);
        if (orig && m.material) {
          m.material.emissive.copy(orig.color);
          m.material.emissiveIntensity = orig.intensity;
        }
      }
    }
    selectedId = id;
    if (!id || !partMeshes.has(id)) {
      selectRing.visible = false;
      return;
    }
    for (const m of partMeshes.get(id)) {
      if (!m.material || !m.material.emissive) continue;
      if (!originalEmissive.has(m)) {
        originalEmissive.set(m, { color: m.material.emissive.clone(), intensity: m.material.emissiveIntensity ?? 0 });
      }
      // Clone material on first highlight so shared materials don't tint other parts
      if (!m.userData._matCloned) {
        m.material = m.material.clone();
        m.userData._matCloned = true;
      }
      m.material.emissive.setHex(0xef4444);
      m.material.emissiveIntensity = 0.22; // <= 0.24 non-destructive highlight
    }
    updateSelectRing(id);
  }

  function flyTo(pos, target) {
    camGoal = { pos: new THREE.Vector3(...pos), target: new THREE.Vector3(...target) };
  }

  function focusPart(id) {
    const node = partNodes.get(id);
    if (!node) return;
    const box = new THREE.Box3().setFromObject(node);
    const center = box.getCenter(new THREE.Vector3());
    const radius = Math.max(0.06, box.getSize(new THREE.Vector3()).length());
    const dir = camera.position.clone().sub(controls.target).normalize();
    flyTo(center.clone().addScaledVector(dir, radius * 1.9).toArray(), center.toArray());
  }

  // Click raycast
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let downPos = null;
  canvas.addEventListener("pointerdown", (e) => { downPos = [e.clientX, e.clientY]; });
  canvas.addEventListener("pointerup", (e) => {
    if (!downPos || Math.hypot(e.clientX - downPos[0], e.clientY - downPos[1]) > 6) return;
    pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
    pointer.y = -(e.clientY / window.innerHeight) * 2 + 1;
    raycaster.setFromCamera(pointer, camera);
    const meshes = [];
    for (const list of partMeshes.values()) {
      for (const m of list) if (m.visible) meshes.push(m);
    }
    const hits = raycaster.intersectObjects(meshes, false);
    if (hits.length > 0 && hits[0].object.userData.partId) {
      onSelectPart(hits[0].object.userData.partId);
    }
  });

  function getHotspotScreenPositions(parts) {
    const out = [];
    const v = new THREE.Vector3();
    for (const p of parts) {
      const node = partNodes.get(p.id);
      if (!node || !node.visible) continue;
      const box = new THREE.Box3().setFromObject(node);
      if (box.isEmpty()) continue;
      box.getCenter(v);
      v.project(camera);
      if (v.z > 1) continue;
      const x = (v.x * 0.5 + 0.5) * window.innerWidth;
      const y = (-v.y * 0.5 + 0.5) * window.innerHeight;
      out.push({ id: p.id, num: p.num, x, y });
    }
    return out;
  }

  function tick() {
    requestAnimationFrame(tick);
    if (camGoal) {
      camera.position.lerp(camGoal.pos, 0.12);
      controls.target.lerp(camGoal.target, 0.12);
      if (camera.position.distanceTo(camGoal.pos) < 0.002) camGoal = null;
    }
    controls.update();
    renderer.render(scene, camera);
  }
  tick();

  return {
    loadModel,
    setExplodeTime,
    setQuality,
    setSidebarOpen,
    setPartVisible,
    selectPart,
    flyTo,
    focusPart,
    setAutoRotate: (on) => { controls.autoRotate = on; controls.autoRotateSpeed = 1.4; },
    getHotspotScreenPositions,
    getPartNode: (id) => partNodes.get(id),
  };
}
