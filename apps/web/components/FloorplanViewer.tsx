"use client";

import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import styles from "@/app/floorplans/floorplans.module.css";
import { buildHouse, SLAB, type BuiltHouse } from "@/lib/floorplan3d";
import type { Layout } from "@/lib/floorplans";

type View = "iso" | "doll" | "plan";
type Settings = { view: View; show: "all" | number; walls: "cut" | "full" };

const CUTAWAY = 0.42;
const EXPLODE_GAP = 3;
const SELECTED = new THREE.Color("#a57f35");
const NONE = new THREE.Color("#000000");
const SUN_OFFSET = new THREE.Vector3(14, 26, 18);

type Props = {
  layout: Layout;
  selectedId?: string | null;
  onSelect?: (roomId: string | null) => void;
};

function floorTarget(house: BuiltHouse, layout: Layout, s: Settings, index: number): THREE.Vector3 {
  if (s.show !== "all") return new THREE.Vector3(0, 0, 0);
  const storey = layout.ceiling_height + SLAB;
  if (s.view === "plan") {
    const widest = Math.max(...house.floors.map((f) => f.bounds.maxX - f.bounds.minX));
    return new THREE.Vector3(index * (widest + 1.5), 0, 0);
  }
  if (s.view === "doll") return new THREE.Vector3(0, index * storey, 0);
  return new THREE.Vector3(0, index * (storey + EXPLODE_GAP), 0);
}

export function FloorplanViewer({ layout, selectedId = null, onSelect }: Props) {
  const stageRef = useRef<HTMLDivElement>(null);
  const labelLayerRef = useRef<HTMLDivElement>(null);
  const [settings, setSettings] = useState<Settings>({ view: "iso", show: "all", walls: "cut" });
  const [failed, setFailed] = useState(false);

  const ctx = useRef<{
    renderer: THREE.WebGLRenderer;
    scene: THREE.Scene;
    camera: THREE.Camera;
    controls: OrbitControls;
    house: BuiltHouse | null;
    labels: { el: HTMLDivElement; roomId: string; floor: number; cx: number; cz: number }[];
  } | null>(null);
  const settingsRef = useRef(settings);
  const layoutRef = useRef(layout);
  const onSelectRef = useRef(onSelect);
  const selectedRef = useRef(selectedId);
  settingsRef.current = settings;
  layoutRef.current = layout;
  onSelectRef.current = onSelect;
  selectedRef.current = selectedId;

  const visible = (floor: number) => settingsRef.current.show === "all" || settingsRef.current.show === floor;

  /** Point a fresh camera at whatever is on show. */
  function frame() {
    const c = ctx.current;
    const stage = stageRef.current;
    if (!c || !c.house || !stage) return;
    const s = settingsRef.current;
    const lay = layoutRef.current;
    const aspect = Math.max(stage.clientWidth, 1) / Math.max(stage.clientHeight, 1);

    const box = new THREE.Box3();
    for (const f of c.house.floors) {
      if (!visible(f.index)) continue;
      const p = floorTarget(c.house, lay, s, f.index);
      box.expandByPoint(new THREE.Vector3(f.bounds.minX + p.x, p.y, f.bounds.minZ + p.z));
      box.expandByPoint(new THREE.Vector3(f.bounds.maxX + p.x, p.y + lay.ceiling_height, f.bounds.maxZ + p.z));
    }
    if (box.isEmpty()) return;
    const centre = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const radius = size.length() / 2;

    let camera: THREE.Camera;
    if (s.view === "doll") {
      const persp = new THREE.PerspectiveCamera(38, aspect, 0.1, 500);
      const fit = radius / Math.tan(THREE.MathUtils.degToRad(19));
      const dist = fit * (aspect < 1 ? 1 / Math.max(aspect, 0.45) : 1) * 0.85;
      persp.position.copy(centre).add(new THREE.Vector3(0.65, 0.75, 1).normalize().multiplyScalar(dist));
      camera = persp;
    } else {
      const halfW = s.view === "plan" ? size.x / 2 + 1 : radius * 1.05;
      const halfH = s.view === "plan" ? size.z / 2 + 1 : radius * 1.05;
      const hh = Math.max(halfH, halfW / aspect);
      const ortho = new THREE.OrthographicCamera(-hh * aspect, hh * aspect, hh, -hh, 0.1, 500);
      if (s.view === "plan") ortho.position.copy(centre).add(new THREE.Vector3(0, 80, 0.01));
      else ortho.position.copy(centre).add(new THREE.Vector3(1, 0.95, 1.25).normalize().multiplyScalar(80));
      camera = ortho;
    }
    camera.lookAt(centre);
    c.controls.dispose();
    const controls = new OrbitControls(camera, c.renderer.domElement);
    controls.target.copy(centre);
    controls.enableDamping = true;
    controls.screenSpacePanning = true;
    controls.maxPolarAngle = Math.PI * 0.48;
    controls.enableRotate = s.view !== "plan";
    controls.update();
    c.camera = camera;
    c.controls = controls;
  }

  // Renderer, lights and the render loop live for the life of the component.
  useEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      setFailed(true);
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    stage.prepend(renderer.domElement);

    const scene = new THREE.Scene();
    scene.add(new THREE.HemisphereLight(0xffffff, 0xa9a196, 2.4));
    const sun = new THREE.DirectionalLight(0xffffff, 2.2);
    sun.position.set(20, 30, 24);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    sun.shadow.bias = -0.0006;
    Object.assign(sun.shadow.camera, { left: -25, right: 25, top: 25, bottom: -25, near: 1, far: 120 });
    scene.add(sun, sun.target);

    const camera = new THREE.PerspectiveCamera();
    ctx.current = { renderer, scene, camera, controls: new OrbitControls(camera, renderer.domElement), house: null, labels: [] };

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const goal = new THREE.Vector3();
    const v = new THREE.Vector3();
    let raf = 0;
    const tick = () => {
      raf = requestAnimationFrame(tick);
      const c = ctx.current;
      if (!c || !c.house) return;
      const s = settingsRef.current;
      const k = reduce ? 1 : 0.14;
      const wallScale = s.walls === "cut" ? CUTAWAY : 1;
      for (const f of c.house.floors) {
        f.group.visible = visible(f.index);
        goal.copy(floorTarget(c.house, layoutRef.current, s, f.index));
        f.group.position.lerp(goal, k);
        f.walls.scale.y += (wallScale - f.walls.scale.y) * k;
      }
      sun.target.position.copy(c.controls.target);
      sun.position.copy(c.controls.target).add(SUN_OFFSET);
      c.controls.update();
      renderer.render(scene, c.camera);

      const w = stage.clientWidth;
      const h = stage.clientHeight;
      for (const label of c.labels) {
        const floor = c.house.floors[label.floor];
        if (!floor || !visible(label.floor)) {
          label.el.style.display = "none";
          continue;
        }
        v.set(label.cx, 0.35, label.cz);
        floor.group.localToWorld(v);
        v.project(c.camera);
        if (v.z > 1 || v.z < -1) {
          label.el.style.display = "none";
          continue;
        }
        label.el.style.display = "";
        label.el.style.transform = `translate(${((v.x + 1) / 2) * w}px, ${((1 - v.y) / 2) * h}px) translate(-50%, -50%)`;
      }
    };
    tick();

    let last = "";
    const resize = () => {
      const w = stage.clientWidth;
      const h = stage.clientHeight;
      if (!w || !h || `${w}x${h}` === last) return;
      const first = last === "";
      last = `${w}x${h}`;
      renderer.setSize(w, h, false);
      const c = ctx.current;
      if (!c) return;
      if (first) {
        frame();
        return;
      }
      if (c.camera instanceof THREE.PerspectiveCamera) c.camera.aspect = w / h;
      if (c.camera instanceof THREE.OrthographicCamera) {
        c.camera.left = -c.camera.top * (w / h);
        c.camera.right = c.camera.top * (w / h);
      }
      (c.camera as THREE.PerspectiveCamera | THREE.OrthographicCamera).updateProjectionMatrix();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(stage);

    // Tap a floor to select its room; drags are for orbiting.
    const ray = new THREE.Raycaster();
    const ndc = new THREE.Vector2();
    let down: [number, number] | null = null;
    const onDown = (e: PointerEvent) => {
      down = [e.clientX, e.clientY];
    };
    const onUp = (e: PointerEvent) => {
      const c = ctx.current;
      if (!down || !c?.house) return;
      const moved = Math.hypot(e.clientX - down[0], e.clientY - down[1]);
      down = null;
      if (moved > 6) return;
      const rect = renderer.domElement.getBoundingClientRect();
      ndc.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
      ray.setFromCamera(ndc, c.camera);
      const targets = c.house.pickable.filter((m) => m.parent?.visible);
      const hit = ray.intersectObjects(targets)[0];
      onSelectRef.current?.(hit ? (hit.object.userData.roomId as string) : null);
    };
    renderer.domElement.addEventListener("pointerdown", onDown);
    renderer.domElement.addEventListener("pointerup", onUp);

    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
      renderer.domElement.removeEventListener("pointerdown", onDown);
      renderer.domElement.removeEventListener("pointerup", onUp);
      ctx.current?.house?.dispose();
      ctx.current?.controls.dispose();
      ctx.current?.labels.forEach((l) => l.el.remove());
      renderer.dispose();
      renderer.domElement.remove();
      ctx.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Rebuild the house whenever the layout changes.
  useEffect(() => {
    const c = ctx.current;
    const layer = labelLayerRef.current;
    if (!c || !layer) return;
    const firstBuild = c.house === null;
    c.house?.dispose();
    c.labels.forEach((l) => l.el.remove());
    const house = buildHouse(layout, c.scene);
    for (const f of house.floors) {
      f.walls.scale.y = settingsRef.current.walls === "cut" ? CUTAWAY : 1;
      f.group.position.copy(floorTarget(house, layout, settingsRef.current, f.index));
    }
    c.house = house;
    c.labels = house.labels.map(({ room, cx, cz }) => {
      const el = document.createElement("div");
      el.className = styles.label;
      el.textContent = room.name;
      layer.appendChild(el);
      return { el, roomId: room.id, floor: room.floor, cx, cz };
    });
    if (typeof settings.show === "number" && settings.show >= layout.floors.length) {
      setSettings((s) => ({ ...s, show: "all" }));
    }
    if (firstBuild) frame();
    paintSelection();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layout]);

  // Re-aim the camera when the view or the floors on show change.
  useEffect(() => {
    frame();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settings.view, settings.show]);

  function paintSelection() {
    const c = ctx.current;
    if (!c?.house) return;
    c.house.floorMaterials.forEach((m, id) => {
      m.emissive.copy(id === selectedRef.current ? SELECTED : NONE);
      m.emissiveIntensity = 0.45;
    });
    c.labels.forEach((l) => l.el.classList.toggle(styles.labelSelected, l.roomId === selectedRef.current));
  }

  useEffect(() => {
    paintSelection();
    const room = layout.rooms.find((r) => r.id === selectedId);
    if (room && settings.show !== "all" && settings.show !== room.floor) {
      setSettings((s) => ({ ...s, show: room.floor }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  const segment = <K extends keyof Settings>(key: K, value: Settings[K], label: string) => (
    <button
      type="button"
      key={String(value)}
      aria-pressed={settings[key] === value}
      onClick={() => setSettings((s) => ({ ...s, [key]: value }))}
    >
      {label}
    </button>
  );

  return (
    <div className={styles.viewer}>
      <div className={styles.controls}>
        <div className={styles.seg} role="group" aria-label="View">
          {segment("view", "iso", "Isometric")}
          {segment("view", "doll", "Dollhouse")}
          {segment("view", "plan", "3D plan")}
        </div>
        {layout.floors.length > 1 && (
          <div className={styles.seg} role="group" aria-label="Floors">
            {segment("show", "all", "All floors")}
            {layout.floors.map((name, i) => segment("show", i, name.replace(/ floor$/i, "")))}
          </div>
        )}
        <div className={styles.seg} role="group" aria-label="Walls">
          {segment("walls", "cut", "Cutaway")}
          {segment("walls", "full", "Full height")}
        </div>
      </div>
      <div ref={stageRef} className={styles.stage}>
        <div ref={labelLayerRef} className={styles.labels} />
        {failed && (
          <p className={styles.stageMessage}>
            3D isn’t available in this browser. Try an up-to-date Chrome, Safari or Edge.
          </p>
        )}
      </div>
    </div>
  );
}
