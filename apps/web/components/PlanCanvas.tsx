"use client";

import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import styles from "@/app/floorplans/floorplans.module.css";
import { KIND_COLOURS, type Room } from "@/lib/floorplans";

/** The uploaded plan picture shown under the rooms so they can be traced. All in metres. */
export type Underlay = { show: boolean; opacity: number; mode: "rooms" | "picture"; x: number; z: number; w: number };

type Rect = { x: number; z: number; w: number; d: number };
type Handle = "move" | "n" | "s" | "e" | "w" | "nw" | "ne" | "sw" | "se";
type View = { x: number; z: number; w: number; h: number };

type Props = {
  rooms: Room[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onChange: (id: string, patch: Rect) => void;
  imageUrl: string | null;
  underlay: Underlay;
  onUnderlay: (u: Underlay) => void;
  /** Zoom out to show the whole picture instead of just the rooms. */
  wholePicture: boolean;
};

const SNAP = 0.15; // an edge this close to another room's edge jumps onto it, so neighbours touch
const GRID = 0.05;
const MIN = 0.5;
const r2 = (n: number) => Math.round(n * 100) / 100;

function nearest(value: number, targets: number[]): number | null {
  let best: number | null = null;
  let distance = SNAP;
  for (const t of targets) {
    const d = Math.abs(t - value);
    if (d < distance) {
      best = t;
      distance = d;
    }
  }
  return best;
}

const snapEdge = (value: number, targets: number[]) => nearest(value, targets) ?? Math.round(value / GRID) * GRID;

/** Slide a whole room: line up whichever of its two edges is closest to a neighbour's edge. */
function snapSpan(start: number, size: number, targets: number[]): number {
  const a = nearest(start, targets);
  const b = nearest(start + size, targets);
  if (a !== null && (b === null || Math.abs(a - start) <= Math.abs(b - (start + size)))) return a;
  if (b !== null) return b - size;
  return Math.round(start / GRID) * GRID;
}

function resized(h: Handle, r: Rect, dx: number, dz: number, xs: number[], zs: number[]): Rect {
  if (h === "move") return { ...r, x: r2(snapSpan(r.x + dx, r.w, xs)), z: r2(snapSpan(r.z + dz, r.d, zs)) };
  let left = r.x;
  let right = r.x + r.w;
  let top = r.z;
  let bottom = r.z + r.d;
  if (h.includes("w")) left = snapEdge(left + dx, xs);
  if (h.includes("e")) right = snapEdge(right + dx, xs);
  if (h.includes("n")) top = snapEdge(top + dz, zs);
  if (h.includes("s")) bottom = snapEdge(bottom + dz, zs);
  if (right - left < MIN) {
    if (h.includes("w")) left = right - MIN;
    else right = left + MIN;
  }
  if (bottom - top < MIN) {
    if (h.includes("n")) top = bottom - MIN;
    else bottom = top + MIN;
  }
  return { x: r2(left), z: r2(top), w: r2(right - left), d: r2(bottom - top) };
}

function bounds(rooms: Room[]): View | null {
  if (!rooms.length) return null;
  const x0 = Math.min(...rooms.map((r) => r.x));
  const z0 = Math.min(...rooms.map((r) => r.z));
  const x1 = Math.max(...rooms.map((r) => r.x + r.w));
  const z1 = Math.max(...rooms.map((r) => r.z + r.d));
  return { x: x0, z: z0, w: x1 - x0, h: z1 - z0 };
}

export function PlanCanvas({ rooms, selectedId, onSelect, onChange, imageUrl, underlay, onUnderlay, wholePicture }: Props) {
  const svgRef = useRef<SVGSVGElement>(null);
  const grab = useRef<
    | { kind: "room"; id: string; handle: Handle; px: number; pz: number; start: Rect; moved: boolean }
    | { kind: "picture"; px: number; pz: number; x: number; z: number }
    | null
  >(null);
  const [live, setLive] = useState<{ id: string; rect: Rect } | null>(null);
  const [frozen, setFrozen] = useState<View | null>(null);
  const [aspect, setAspect] = useState(1);

  useEffect(() => {
    if (!imageUrl) return;
    const img = new Image();
    img.onload = () => img.naturalWidth > 0 && setAspect(img.naturalHeight / img.naturalWidth);
    img.src = imageUrl;
  }, [imageUrl]);

  const pictureH = underlay.w * aspect;
  const showPicture = !!imageUrl && underlay.show;
  const shown = rooms.map((r) => (live && live.id === r.id ? { ...r, ...live.rect } : r));

  const box = bounds(shown);
  let view: View;
  if (showPicture && (wholePicture || !box)) {
    view = { x: underlay.x, z: underlay.z, w: underlay.w, h: pictureH };
  } else if (box) {
    view = { x: box.x, z: box.z, w: box.w, h: box.h };
  } else {
    view = { x: 0, z: 0, w: 10, h: 8 };
  }
  const pad = Math.max(1, Math.max(view.w, view.h) * 0.12);
  const auto: View = { x: view.x - pad, z: view.z - pad, w: view.w + pad * 2, h: view.h + pad * 2 };
  const vb = frozen ?? auto; // the view holds still while something is being dragged, so it doesn't jump
  const unit = Math.max(vb.w, vb.h) / 100; // one "pixel-ish" step in metres, for handles and lines

  function toMetres(e: PointerEvent<SVGElement>): { x: number; z: number } | null {
    const svg = svgRef.current;
    const matrix = svg?.getScreenCTM();
    if (!svg || !matrix) return null;
    const point = svg.createSVGPoint();
    point.x = e.clientX;
    point.y = e.clientY;
    const p = point.matrixTransform(matrix.inverse());
    return { x: p.x, z: p.y };
  }

  function startRoom(e: PointerEvent<SVGElement>, room: Room, handle: Handle) {
    const at = toMetres(e);
    if (!at) return;
    e.preventDefault();
    e.stopPropagation();
    svgRef.current?.setPointerCapture(e.pointerId);
    svgRef.current?.focus();
    onSelect(room.id);
    setFrozen(auto);
    grab.current = { kind: "room", id: room.id, handle, px: at.x, pz: at.z, start: { x: room.x, z: room.z, w: room.w, d: room.d }, moved: false };
  }

  function startPicture(e: PointerEvent<SVGElement>) {
    if (underlay.mode !== "picture") {
      onSelect(null);
      return;
    }
    const at = toMetres(e);
    if (!at) return;
    e.preventDefault();
    svgRef.current?.setPointerCapture(e.pointerId);
    setFrozen(auto);
    grab.current = { kind: "picture", px: at.x, pz: at.z, x: underlay.x, z: underlay.z };
  }

  function move(e: PointerEvent<SVGSVGElement>) {
    const g = grab.current;
    const at = toMetres(e);
    if (!g || !at) return;
    if (g.kind === "picture") {
      onUnderlay({ ...underlay, x: r2(g.x + at.x - g.px), z: r2(g.z + at.z - g.pz) });
      return;
    }
    const others = rooms.filter((r) => r.id !== g.id);
    const xs = others.flatMap((r) => [r.x, r.x + r.w]);
    const zs = others.flatMap((r) => [r.z, r.z + r.d]);
    const rect = resized(g.handle, g.start, at.x - g.px, at.z - g.pz, xs, zs);
    if (rect.x !== g.start.x || rect.z !== g.start.z || rect.w !== g.start.w || rect.d !== g.start.d) g.moved = true;
    setLive({ id: g.id, rect });
  }

  function up() {
    const g = grab.current;
    grab.current = null;
    if (g && g.kind === "room" && g.moved && live && live.id === g.id) onChange(g.id, live.rect);
    setLive(null);
    setFrozen(null);
  }

  function key(e: KeyboardEvent<SVGSVGElement>) {
    const room = rooms.find((r) => r.id === selectedId);
    if (!room) return;
    const step = e.shiftKey ? 0.25 : GRID;
    const arrows: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step],
    };
    const move = arrows[e.key];
    if (!move) return;
    e.preventDefault();
    onChange(room.id, { x: r2(room.x + move[0]), z: r2(room.z + move[1]), w: room.w, d: room.d });
  }

  const hs = Math.max(0.1, unit * 1.6); // handle size in metres
  const handles = (r: Rect): { h: Handle; x: number; z: number; cursor: string }[] => {
    const cx = r.x + r.w / 2;
    const cz = r.z + r.d / 2;
    const x1 = r.x + r.w;
    const z1 = r.z + r.d;
    return [
      { h: "nw", x: r.x, z: r.z, cursor: "nwse-resize" }, { h: "n", x: cx, z: r.z, cursor: "ns-resize" },
      { h: "ne", x: x1, z: r.z, cursor: "nesw-resize" }, { h: "e", x: x1, z: cz, cursor: "ew-resize" },
      { h: "se", x: x1, z: z1, cursor: "nwse-resize" }, { h: "s", x: cx, z: z1, cursor: "ns-resize" },
      { h: "sw", x: r.x, z: z1, cursor: "nesw-resize" }, { h: "w", x: r.x, z: cz, cursor: "ew-resize" },
    ];
  };

  const picking = underlay.mode === "picture";

  return (
    <svg
      ref={svgRef}
      className={styles.planCanvas}
      viewBox={`${r2(vb.x)} ${r2(vb.z)} ${r2(vb.w)} ${r2(vb.h)}`}
      role="application"
      tabIndex={0}
      aria-label="Floor plan seen from above. Drag a room to move it, drag its handles to resize it, or select a room and use the arrow keys to nudge it."
      onPointerMove={move}
      onPointerUp={up}
      onPointerCancel={up}
      onKeyDown={key}
    >
      <rect x={vb.x} y={vb.z} width={vb.w} height={vb.h} fill="#fff" onPointerDown={startPicture} style={{ cursor: picking ? "move" : "default" }} />
      {showPicture && (
        <image
          href={imageUrl!}
          x={underlay.x}
          y={underlay.z}
          width={underlay.w}
          height={pictureH}
          preserveAspectRatio="none"
          opacity={underlay.opacity}
          pointerEvents={picking ? "all" : "none"}
          onPointerDown={startPicture}
          style={{ cursor: picking ? "move" : "default" }}
        />
      )}

      {shown.map((r) => {
        const selected = r.id === selectedId;
        const fill = showPicture ? 0.5 : 0.85;
        const fontSize = Math.max(unit * 1.4, Math.min(0.32, r.w / 7));
        return (
          <g key={r.id} pointerEvents={picking ? "none" : "all"}>
            <rect
              x={r.x} y={r.z} width={r.w} height={r.d}
              fill={KIND_COLOURS[r.kind]} fillOpacity={fill}
              stroke={selected ? "#1f6fb2" : "#2a2623"} strokeWidth={selected ? unit * 0.6 : unit * 0.35}
              style={{ cursor: "move" }}
              onPointerDown={(e) => startRoom(e, r, "move")}
            />
            <text x={r.x + r.w / 2} y={r.z + r.d / 2} fontSize={fontSize} textAnchor="middle" dominantBaseline="central" pointerEvents="none" style={{ userSelect: "none" }} fill="#1c1a19">
              {r.name}
            </text>
            <text x={r.x + r.w / 2} y={r.z + r.d / 2 + fontSize * 1.2} fontSize={fontSize * 0.75} textAnchor="middle" dominantBaseline="central" pointerEvents="none" style={{ userSelect: "none" }} fill="#3b3733">
              {r.w} × {r.d} m
            </text>
          </g>
        );
      })}

      {!picking &&
        shown
          .filter((r) => r.id === selectedId)
          .flatMap((r) =>
            handles(r).map((p) => (
              <rect
                key={`${r.id}-${p.h}`}
                x={p.x - hs / 2} y={p.z - hs / 2} width={hs} height={hs}
                fill="#fff" stroke="#1f6fb2" strokeWidth={unit * 0.4}
                style={{ cursor: p.cursor }}
                onPointerDown={(e) => startRoom(e, r, p.h)}
              />
            )),
          )}
    </svg>
  );
}
