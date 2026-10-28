/**
 * Builds a 3D house from a confirmed floor plan layout. Plain three.js, no React, so it can be
 * tested and reused (for example by walkthrough camera paths later).
 */
import * as THREE from "three";
import { KIND_COLOURS, type Layout, type Room } from "@/lib/floorplans";

export const WALL_THICKNESS = 0.09;
export const FLOOR_TOP = 0.04;
export const SLAB = 0.2;
const DOOR_WIDTH = 0.85;
const EDGE_TOLERANCE = 0.15;

type Opening = { axis: "x" | "z"; line: number; from: number; to: number };

export type BuiltFloor = {
  index: number;
  group: THREE.Group;
  walls: THREE.Group;
  bounds: { minX: number; maxX: number; minZ: number; maxZ: number };
};

export type BuiltHouse = {
  floors: BuiltFloor[];
  pickable: THREE.Mesh[];
  floorMaterials: Map<string, THREE.MeshStandardMaterial>;
  labels: { room: Room; cx: number; cz: number }[];
  dispose: () => void;
};

const isStairs = (r: Room) => /stair/i.test(r.name);

function centredOpening(axis: "x" | "z", line: number, from: number, to: number): Opening | null {
  const span = to - from;
  if (span < 0.5) return null;
  const width = Math.min(DOOR_WIDTH, span - 0.1);
  const mid = (from + to) / 2;
  return { axis, line, from: mid - width / 2, to: mid + width / 2 };
}

/** Where each door sits: the middle of the wall two rooms share, or an outside wall. */
export function doorOpenings(layout: Layout): Map<number, Opening[]> {
  const byId = new Map(layout.rooms.map((r) => [r.id, r]));
  const result = new Map<number, Opening[]>();
  const add = (floor: number, o: Opening | null) => {
    if (!o) return;
    result.set(floor, [...(result.get(floor) ?? []), o]);
  };

  for (const door of layout.doors) {
    const a = byId.get(door.a);
    if (!a) continue;

    if (door.b === "outside") {
      const onFloor = layout.rooms.filter((r) => r.floor === a.floor);
      const maxZ = Math.max(...onFloor.map((r) => r.z + r.d));
      const minZ = Math.min(...onFloor.map((r) => r.z));
      const maxX = Math.max(...onFloor.map((r) => r.x + r.w));
      const minX = Math.min(...onFloor.map((r) => r.x));
      // Prefer the front of the house (bottom of the plan), then the back, then the sides.
      if (Math.abs(a.z + a.d - maxZ) < EDGE_TOLERANCE) add(a.floor, centredOpening("x", a.z + a.d, a.x, a.x + a.w));
      else if (Math.abs(a.z - minZ) < EDGE_TOLERANCE) add(a.floor, centredOpening("x", a.z, a.x, a.x + a.w));
      else if (Math.abs(a.x - minX) < EDGE_TOLERANCE) add(a.floor, centredOpening("z", a.x, a.z, a.z + a.d));
      else if (Math.abs(a.x + a.w - maxX) < EDGE_TOLERANCE) add(a.floor, centredOpening("z", a.x + a.w, a.z, a.z + a.d));
      continue;
    }

    const b = byId.get(door.b);
    if (!b || b.floor !== a.floor) continue;
    const overlapZ: [number, number] = [Math.max(a.z, b.z), Math.min(a.z + a.d, b.z + b.d)];
    const overlapX: [number, number] = [Math.max(a.x, b.x), Math.min(a.x + a.w, b.x + b.w)];
    if (Math.abs(a.x + a.w - b.x) < EDGE_TOLERANCE) add(a.floor, centredOpening("z", b.x, ...overlapZ));
    else if (Math.abs(b.x + b.w - a.x) < EDGE_TOLERANCE) add(a.floor, centredOpening("z", a.x, ...overlapZ));
    else if (Math.abs(a.z + a.d - b.z) < EDGE_TOLERANCE) add(a.floor, centredOpening("x", b.z, ...overlapX));
    else if (Math.abs(b.z + b.d - a.z) < EDGE_TOLERANCE) add(a.floor, centredOpening("x", a.z, ...overlapX));
  }
  return result;
}

function subtract(from: number, to: number, cuts: [number, number][]): [number, number][] {
  let segments: [number, number][] = [[from, to]];
  for (const [a, b] of cuts) {
    const next: [number, number][] = [];
    for (const [p, q] of segments) {
      if (b <= p || a >= q) {
        next.push([p, q]);
        continue;
      }
      if (a > p) next.push([p, a]);
      if (b < q) next.push([b, q]);
    }
    segments = next;
  }
  return segments.filter(([p, q]) => q - p > 0.05);
}

export function buildHouse(layout: Layout, parent: THREE.Object3D): BuiltHouse {
  const geometries: THREE.BufferGeometry[] = [];
  const materials: THREE.Material[] = [];
  const shared = new Map<string, THREE.MeshStandardMaterial>();
  const mat = (colour: string) => {
    let m = shared.get(colour);
    if (!m) {
      m = new THREE.MeshStandardMaterial({ color: colour, roughness: 0.85 });
      shared.set(colour, m);
      materials.push(m);
    }
    return m;
  };
  const box = (w: number, h: number, d: number, m: THREE.Material | THREE.Material[], shadow = true) => {
    const g = new THREE.BoxGeometry(w, h, d);
    geometries.push(g);
    const mesh = new THREE.Mesh(g, m);
    mesh.castShadow = shadow;
    mesh.receiveShadow = true;
    return mesh;
  };

  // Brand tokens: plaster walls, ink cut line on top of each wall.
  const wallSide = mat("#fafbf9");
  const wallTop = mat("#1e2a2f");
  const slab = mat("#8f877c");
  const stepMat = mat("#b8ab9b");
  const wallMats = [wallSide, wallSide, wallTop, wallSide, wallSide, wallSide];

  const height = layout.ceiling_height;
  const openings = doorOpenings(layout);
  const floorMaterials = new Map<string, THREE.MeshStandardMaterial>();
  const pickable: THREE.Mesh[] = [];
  const stairFloors = new Set(layout.rooms.filter(isStairs).map((r) => r.floor));

  const floors: BuiltFloor[] = layout.floors.map((_, index) => {
    const group = new THREE.Group();
    const walls = new THREE.Group();
    group.add(walls);
    parent.add(group);
    const rooms = layout.rooms.filter((r) => r.floor === index);
    const bounds = rooms.length
      ? {
          minX: Math.min(...rooms.map((r) => r.x)),
          maxX: Math.max(...rooms.map((r) => r.x + r.w)),
          minZ: Math.min(...rooms.map((r) => r.z)),
          maxZ: Math.max(...rooms.map((r) => r.z + r.d)),
        }
      : { minX: 0, maxX: 1, minZ: 0, maxZ: 1 };
    return { index, group, walls, bounds };
  });

  for (const room of layout.rooms) {
    const floor = floors[room.floor];
    if (!floor) continue;
    const stairwell = isStairs(room) && stairFloors.has(room.floor - 1) && !stairFloors.has(room.floor + 1);

    if (!stairwell) {
      const top = new THREE.MeshStandardMaterial({ color: KIND_COLOURS[room.kind] ?? KIND_COLOURS.other, roughness: 0.9 });
      materials.push(top);
      floorMaterials.set(room.id, top);
      const slabMesh = box(room.w, SLAB, room.d, [slab, slab, top, slab, slab, slab], false);
      slabMesh.position.set(room.x + room.w / 2, FLOOR_TOP - SLAB / 2, room.z + room.d / 2);
      slabMesh.userData.roomId = room.id;
      floor.group.add(slabMesh);
      pickable.push(slabMesh);
    }

    // Stairs rise along the room's longer side to the floor above.
    if (isStairs(room) && stairFloors.has(room.floor + 1)) {
      const steps = Math.max(8, Math.round((height + SLAB) / 0.2));
      const alongZ = room.d >= room.w;
      const run = (alongZ ? room.d : room.w) / steps;
      const rise = (height + SLAB) / steps;
      for (let i = 0; i < steps; i++) {
        const h = (i + 1) * rise;
        const step = alongZ ? box(room.w - 0.1, h, run, stepMat) : box(run, h, room.d - 0.1, stepMat);
        if (alongZ) step.position.set(room.x + room.w / 2, FLOOR_TOP + h / 2, room.z + room.d - run * (i + 0.5));
        else step.position.set(room.x + room.w - run * (i + 0.5), FLOOR_TOP + h / 2, room.z + room.d / 2);
        floor.group.add(step);
      }
    }

    const wallHeight = stairwell ? 1.0 : height;
    const t = WALL_THICKNESS;
    const sides = [
      { axis: "x" as const, line: room.z, from: room.x + t, to: room.x + room.w - t, at: room.z + t / 2 },
      { axis: "x" as const, line: room.z + room.d, from: room.x + t, to: room.x + room.w - t, at: room.z + room.d - t / 2 },
      { axis: "z" as const, line: room.x, from: room.z, to: room.z + room.d, at: room.x + t / 2 },
      { axis: "z" as const, line: room.x + room.w, from: room.z, to: room.z + room.d, at: room.x + room.w - t / 2 },
    ];
    const floorOpenings = openings.get(room.floor) ?? [];
    for (const side of sides) {
      const cuts = floorOpenings
        .filter((o) => o.axis === side.axis && Math.abs(o.line - side.line) < EDGE_TOLERANCE)
        .map((o) => [o.from, o.to] as [number, number]);
      // A stairwell is open to the landing on its short sides.
      if (stairwell && (side.axis === "x") === (room.d >= room.w)) continue;
      for (const [p, q] of subtract(side.from, side.to, cuts)) {
        const len = q - p;
        const wall = side.axis === "x" ? box(len, wallHeight, t, wallMats) : box(t, wallHeight, len, wallMats);
        if (side.axis === "x") wall.position.set((p + q) / 2, FLOOR_TOP + wallHeight / 2, side.at);
        else wall.position.set(side.at, FLOOR_TOP + wallHeight / 2, (p + q) / 2);
        floor.walls.add(wall);
      }
    }
  }

  const labels = layout.rooms
    .filter((r) => floors[r.floor] && !(r.w * r.d < 2.5 && r.kind === "storage"))
    .map((room) => ({ room, cx: room.x + room.w / 2, cz: room.z + room.d / 2 }));

  return {
    floors,
    pickable,
    floorMaterials,
    labels,
    dispose: () => {
      floors.forEach((f) => parent.remove(f.group));
      geometries.forEach((g) => g.dispose());
      materials.forEach((m) => m.dispose());
    },
  };
}
