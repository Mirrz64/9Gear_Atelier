"use client";

import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { Furniture, Room, RoomCheck, RoomIssue, Wall } from "@/lib/floorplans";
import styles from "@/app/floorplans/floorplans.module.css";

type Props = {
  room: Room;
  pieces: Furniture[];
  /** Where the doors and windows are, from the server's check. */
  openings: Pick<RoomCheck, "doors" | "windows"> | null;
  issues: RoomIssue[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  /** The full, new list of furniture for this room. */
  onChange: (pieces: Furniture[]) => void;
  /** The selected door or window, if any (doors and windows are picked by their index in the layout). */
  opening?: OpeningRef | null;
  onOpening?: (o: OpeningRef | null) => void;
  /** A door or window moved along its wall, changed width, or (windows only) was removed. */
  onOpeningChange?: (o: OpeningRef, patch: { offset?: number; width?: number; remove?: boolean }) => void;
};

export type OpeningRef = { kind: "door" | "window"; index: number };

const STEP = 0.05; // metres a piece moves when dragged or nudged with the arrow keys
const SNAP = 0.1; // how close an edge must get to a wall or another piece to jump onto it
const PAD = 0.3;
const WALL = 0.12;
const SWING = 0.9; // the clear space kept in front of a door, as the checker uses it

const COLOURS: Record<string, string> = {
  bed: "#ece8e2", bedside_table: "#8c684c", wardrobe: "#785c46", dresser: "#926e50", desk: "#9a7656",
  chair: "#b08d6a", armchair: "#a9805f", sofa: "#a38a74", coffee_table: "#8f6f55", tv_unit: "#5f5a57",
  dining_table: "#9a7656", dining_chair: "#b08d6a", bookshelf: "#6f5540", kitchen_counter: "#b9b2a6",
  rug: "#d8cdbd", plant: "#7d9a6b", lamp: "#e6d28a", other: "#a29b94",
  round_table: "#d9c9ad", long_table: "#d2bf9f", chair_row: "#9c9287", pew: "#8a6a49", stage: "#6d5a80",
  lectern: "#7a6650", altar: "#b6a27c",
};
const HAS_BACK = new Set(["bed", "sofa", "armchair", "chair", "dining_chair", "desk"]);
const BACK_SIDE: Record<number, Wall> = { 0: "n", 90: "e", 180: "s", 270: "w" }; // opposite the way the front faces
const DRAW_ORDER: Record<string, number> = { rug: 0, lamp: 2 };

const sameRef = (a: OpeningRef, b: OpeningRef) => a.kind === b.kind && a.index === b.index;
const r2 = (n: number) => Math.round(n * 100) / 100;
const clamp = (n: number, lo: number, hi: number) => Math.min(Math.max(n, lo), Math.max(lo, hi));

/** Sizes (metres, as seen from above) for pieces added by hand. */
export const NEW_PIECES: { type: string; name: string; w: number; d: number }[] = [
  { type: "bed", name: "Double bed", w: 1.6, d: 2.0 },
  { type: "bedside_table", name: "Bedside table", w: 0.45, d: 0.4 },
  { type: "wardrobe", name: "Wardrobe", w: 1.5, d: 0.6 },
  { type: "dresser", name: "Dresser", w: 1.2, d: 0.5 },
  { type: "desk", name: "Desk", w: 1.2, d: 0.6 },
  { type: "chair", name: "Chair", w: 0.5, d: 0.5 },
  { type: "armchair", name: "Armchair", w: 0.8, d: 0.8 },
  { type: "sofa", name: "Sofa", w: 2.1, d: 0.9 },
  { type: "coffee_table", name: "Coffee table", w: 1.0, d: 0.6 },
  { type: "tv_unit", name: "TV unit", w: 1.4, d: 0.4 },
  { type: "dining_table", name: "Dining table", w: 1.6, d: 0.9 },
  { type: "bookshelf", name: "Bookshelf", w: 0.9, d: 0.3 },
  { type: "rug", name: "Rug", w: 2.0, d: 1.4 },
  { type: "plant", name: "Plant", w: 0.4, d: 0.4 },
  { type: "lamp", name: "Lamp", w: 0.3, d: 0.3 },
];

/** A piece turned a quarter-turn clockwise (seen from above) about its own centre, kept inside the room. */
export function turnPiece(p: Furniture, room: Room): Furniture {
  const cx = p.x + p.w / 2;
  const cz = p.z + p.d / 2;
  const w = p.d;
  const d = p.w;
  return {
    ...p,
    w,
    d,
    x: r2(clamp(cx - w / 2, 0, room.w - w)),
    z: r2(clamp(cz - d / 2, 0, room.d - d)),
    rotation: (((p.rotation + 90) % 360) as Furniture["rotation"]),
  };
}

/** Where a piece lands along one axis: the nearest wall or neighbouring edge within reach, else the 5 cm grid. */
function snapAxis(value: number, size: number, limit: number, edges: number[]): number {
  let best = Math.round(value / STEP) * STEP;
  let bestDistance = SNAP;
  const candidates = [0, limit - size];
  for (const e of edges) candidates.push(e, e - size); // flush beside a neighbour, or lined up with its edge
  for (const c of candidates) {
    const distance = Math.abs(c - value);
    if (distance < bestDistance) {
      best = c;
      bestDistance = distance;
    }
  }
  return r2(clamp(best, 0, limit - size));
}

function place(p: Furniture, x: number, z: number, room: Room, others: Furniture[], snap: boolean): Furniture {
  if (!snap) return { ...p, x: r2(clamp(x, 0, room.w - p.w)), z: r2(clamp(z, 0, room.d - p.d)) };
  const xs = others.flatMap((o) => [o.x, o.x + o.w]);
  const zs = others.flatMap((o) => [o.z, o.z + o.d]);
  return { ...p, x: snapAxis(x, p.w, room.w, xs), z: snapAxis(z, p.d, room.d, zs) };
}

/** Where a door or window's centre lands along its wall: kept fully on the wall, on the 5 cm grid unless Alt is held. */
function openingOffset(along: number, width: number, wall: Wall, room: Room, snap: boolean): number {
  const length = wall === "n" || wall === "s" ? room.w : room.d;
  const value = snap ? Math.round(along / STEP) * STEP : along;
  return r2(clamp(value, width / 2, length - width / 2));
}

function openingRect(wall: Wall, offset: number, width: number, depth: number, room: Room) {
  const lo = offset - width / 2;
  if (wall === "n") return { x: lo, y: -depth, w: width, h: depth };
  if (wall === "s") return { x: lo, y: room.d, w: width, h: depth };
  if (wall === "w") return { x: -depth, y: lo, w: depth, h: width };
  return { x: room.w, y: lo, w: depth, h: width };
}

function swingRect(wall: Wall, offset: number, width: number, room: Room) {
  const lo = offset - width / 2;
  if (wall === "n") return { x: lo, y: 0, w: width, h: SWING };
  if (wall === "s") return { x: lo, y: room.d - SWING, w: width, h: SWING };
  if (wall === "w") return { x: 0, y: lo, w: SWING, h: width };
  return { x: room.w - SWING, y: lo, w: SWING, h: width };
}

export function RoomEditor({ room, pieces, openings, issues, selectedId, onSelect, onChange, opening = null, onOpening, onOpeningChange }: Props) {
  const svgRef = useRef<SVGSVGElement>(null);
  const grab = useRef<{ id: string; dx: number; dz: number; moved: boolean } | null>(null);
  const [drag, setDrag] = useState<{ id: string; x: number; z: number } | null>(null);
  const openGrab = useRef<{ ref: OpeningRef; wall: Wall; width: number; moved: boolean } | null>(null);
  const [openDrag, setOpenDrag] = useState<{ ref: OpeningRef; offset: number } | null>(null);

  const flagged = new Set(issues.map((i) => i.piece).filter((id): id is string => !!id));
  const shown = pieces.map((p) => (drag && drag.id === p.id ? { ...p, x: drag.x, z: drag.z } : p));
  const ordered = [...shown].sort((a, b) => (DRAW_ORDER[a.type] ?? 1) - (DRAW_ORDER[b.type] ?? 1));

  function toMetres(e: PointerEvent<SVGElement>): { x: number; z: number } | null {
    const svg = svgRef.current;
    const matrix = svg?.getScreenCTM();
    if (!svg || !matrix) return null;
    const point = svg.createSVGPoint();
    point.x = e.clientX;
    point.y = e.clientY;
    const local = point.matrixTransform(matrix.inverse());
    return { x: local.x, z: local.y };
  }

  function down(e: PointerEvent<SVGGElement>, p: Furniture) {
    const at = toMetres(e);
    if (!at) return;
    e.preventDefault();
    e.stopPropagation();
    svgRef.current?.setPointerCapture(e.pointerId);
    svgRef.current?.focus();
    onSelect(p.id);
    grab.current = { id: p.id, dx: at.x - p.x, dz: at.z - p.z, moved: false };
  }

  function downOpening(e: PointerEvent<SVGElement>, ref: OpeningRef, wall: Wall, width: number) {
    e.preventDefault();
    e.stopPropagation();
    svgRef.current?.setPointerCapture(e.pointerId);
    svgRef.current?.focus();
    onSelect(null);
    onOpening?.(ref);
    openGrab.current = { ref, wall, width, moved: false };
  }

  function move(e: PointerEvent<SVGSVGElement>) {
    const og = openGrab.current;
    if (og) {
      const at = toMetres(e);
      if (!at) return;
      const along = og.wall === "n" || og.wall === "s" ? at.x : at.z;
      const next = openingOffset(along, og.width, og.wall, room, !e.altKey);
      og.moved = true;
      setOpenDrag({ ref: og.ref, offset: next });
      return;
    }
    const g = grab.current;
    const at = toMetres(e);
    if (!g || !at) return;
    const piece = pieces.find((p) => p.id === g.id);
    if (!piece) return;
    const next = place(piece, at.x - g.dx, at.z - g.dz, room, pieces.filter((o) => o.id !== g.id), !e.altKey);
    if (next.x !== piece.x || next.z !== piece.z) g.moved = true;
    setDrag({ id: g.id, x: next.x, z: next.z });
  }

  function up() {
    const og = openGrab.current;
    if (og) {
      openGrab.current = null;
      if (og.moved && openDrag) onOpeningChange?.(og.ref, { offset: openDrag.offset });
      setOpenDrag(null);
      return;
    }
    const g = grab.current;
    grab.current = null;
    if (!g || !drag || !g.moved) {
      setDrag(null);
      return;
    }
    onChange(pieces.map((p) => (p.id === drag.id ? { ...p, x: drag.x, z: drag.z } : p)));
    setDrag(null);
  }

  function openingKey(e: KeyboardEvent<SVGSVGElement>): boolean {
    if (!opening || !onOpeningChange) return false;
    const list = opening.kind === "door" ? openings?.doors : openings?.windows;
    const current = list?.find((o) => o.index === opening.index);
    if (!current) return false;
    const step = e.shiftKey ? 0.25 : 0.05;
    const forward = e.key === "ArrowRight" || e.key === "ArrowDown";
    const backward = e.key === "ArrowLeft" || e.key === "ArrowUp";
    if (forward || backward) {
      e.preventDefault();
      onOpeningChange(opening, { offset: r2(current.offset + (forward ? step : -step)) });
    } else if (e.key === "+" || e.key === "=") {
      e.preventDefault();
      onOpeningChange(opening, { width: r2(current.width + 0.1) });
    } else if (e.key === "-" || e.key === "_") {
      e.preventDefault();
      onOpeningChange(opening, { width: r2(current.width - 0.1) });
    } else if ((e.key === "Delete" || e.key === "Backspace") && opening.kind === "window") {
      e.preventDefault();
      onOpening?.(null);
      onOpeningChange(opening, { remove: true });
    } else if (e.key === "Escape") {
      onOpening?.(null);
    } else {
      return false;
    }
    return true;
  }

  function key(e: KeyboardEvent<SVGSVGElement>) {
    if (openingKey(e)) return;
    const p = pieces.find((q) => q.id === selectedId);
    if (!p) return;
    const step = e.shiftKey ? STEP * 5 : STEP;
    const arrows: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step],
    };
    if (arrows[e.key]) {
      e.preventDefault();
      const [dx, dz] = arrows[e.key];
      onChange(pieces.map((q) => (q.id === p.id ? place(q, q.x + dx, q.z + dz, room, [], false) : q)));
    } else if (e.key === "r" || e.key === "R") {
      e.preventDefault();
      onChange(pieces.map((q) => (q.id === p.id ? turnPiece(q, room) : q)));
    } else if (e.key === "Delete" || e.key === "Backspace") {
      e.preventDefault();
      onSelect(null);
      onChange(pieces.filter((q) => q.id !== p.id));
    } else if (e.key === "Escape") {
      onSelect(null);
    }
  }

  function renderOpening(ref: OpeningRef, wall: Wall, offset: number, width: number, fill: string) {
    const r = openingRect(wall, offset, width, WALL, room);
    const hit = openingRect(wall, offset, Math.max(width, 0.5), 0.36, room); // a bigger target than the drawn opening
    const chosen = opening !== null && sameRef(opening, ref);
    const key = `${ref.kind}-${ref.index}`;
    return (
      <g key={key} style={{ cursor: openDrag && sameRef(openDrag.ref, ref) ? "grabbing" : "grab" }}
        onPointerDown={(e) => downOpening(e, ref, wall, width)}>
        <title>{ref.kind === "door" ? "Door: drag along the wall to move it" : "Window: drag along the wall to move it"}</title>
        <rect x={hit.x - (wall === "w" ? 0.12 : 0)} y={hit.y - (wall === "n" ? 0.12 : 0)} width={hit.w} height={hit.h} fill="#000" fillOpacity={0} />
        <rect x={r.x} y={r.y} width={r.w} height={r.h} fill={fill} stroke={chosen ? "#1f6fb2" : "none"} strokeWidth={0.04} />
      </g>
    );
  }

  return (
    <svg
      ref={svgRef}
      className={styles.roomEditor}
      viewBox={`${-PAD} ${-PAD} ${r2(room.w + PAD * 2)} ${r2(room.d + PAD * 2)}`}
      role="application"
      tabIndex={0}
      aria-label={`${room.name} seen from above. Drag a piece, door or window to move it. With a piece selected, use the arrow keys to nudge it, R to turn it and Delete to remove it.`}
      onPointerMove={move}
      onPointerUp={up}
      onPointerCancel={up}
      onPointerDown={() => {
        onSelect(null);
        onOpening?.(null);
      }}
      onKeyDown={key}
    >
      <rect x={0} y={0} width={room.w} height={room.d} fill="#c4a482" />
      {openings?.doors.map((d, i) => {
        const s = swingRect(d.wall, d.offset, d.width, room);
        return <rect key={`swing-${i}`} x={s.x} y={s.y} width={s.w} height={s.h} fill="none" stroke="#a6763f" strokeWidth={0.015} strokeDasharray="0.06 0.05" />;
      })}
      <rect x={-WALL / 2} y={-WALL / 2} width={room.w + WALL} height={room.d + WALL} fill="none" stroke="#3a3532" strokeWidth={WALL} />
      {openings?.doors.map((d) => {
        const ref: OpeningRef = { kind: "door", index: d.index };
        return renderOpening(ref, d.wall, openDrag && sameRef(openDrag.ref, ref) ? openDrag.offset : d.offset, d.width, "#a6763f");
      })}
      {openings?.windows.map((w) => {
        const ref: OpeningRef = { kind: "window", index: w.index };
        return renderOpening(ref, w.wall, openDrag && sameRef(openDrag.ref, ref) ? openDrag.offset : w.offset, w.width, "#7fb3d5");
      })}

      {ordered.map((p) => {
        const label = p.name || p.type.replace(/_/g, " ");
        const selected = p.id === selectedId;
        const bad = flagged.has(p.id);
        const fontSize = clamp(Math.min(0.16, (p.w - 0.06) / (label.length * 0.55)), 0.08, 0.16);
        const t = Math.min(0.16, p.w / 3, p.d / 3);
        const back = BACK_SIDE[p.rotation] ?? "n";
        const strip = { n: [p.x, p.z, p.w, t], s: [p.x, p.z + p.d - t, p.w, t], w: [p.x, p.z, t, p.d], e: [p.x + p.w - t, p.z, t, p.d] }[back];
        return (
          <g key={p.id} onPointerDown={(e) => down(e, p)} style={{ cursor: drag?.id === p.id ? "grabbing" : "grab" }}>
            <title>{label}</title>
            <rect
              x={p.x} y={p.z} width={p.w} height={p.d} rx={0.04}
              fill={COLOURS[p.type] ?? COLOURS.other}
              fillOpacity={p.type === "rug" ? 0.7 : 1}
              stroke={bad ? "#c0392b" : selected ? "#1f6fb2" : "#282422"}
              strokeWidth={bad || selected ? 0.04 : 0.012}
            />
            {HAS_BACK.has(p.type) && <rect x={strip[0]} y={strip[1]} width={strip[2]} height={strip[3]} fill="#000" fillOpacity={0.22} pointerEvents="none" />}
            {p.type !== "lamp" && p.type !== "rug" && (
              <text x={p.x + p.w / 2} y={p.z + p.d / 2} fontSize={fontSize} textAnchor="middle" dominantBaseline="central" fill="#1c1a19" pointerEvents="none" style={{ userSelect: "none" }}>
                {label}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
