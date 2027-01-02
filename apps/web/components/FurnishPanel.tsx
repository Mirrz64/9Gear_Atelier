"use client";

import { useEffect, useState } from "react";
import { QuotePanel } from "@/components/QuotePanel";
import { RoomEditor, NEW_PIECES, turnPiece, type OpeningRef } from "@/components/RoomEditor";
import { StylePicker } from "@/components/StylePicker";
import { ModeToggle } from "@/components/ModeToggle";
import { ApiError, downloadImage, fileUrl, getStyles, type Mode, type StyleLibrary } from "@/lib/api";
import {
  ARRANGEMENT_LABELS, checkRoom, eventLayout, furnishRoom, type EventArrangement, renderRoom, type FloorPlan, type Furniture, type Layout, type RoomCheck, type RoomRender, type Wall,
} from "@/lib/floorplans";
import styles from "@/app/floorplans/floorplans.module.css";

type Props = {
  plan: FloorPlan;
  layout: Layout;
  dirty: boolean;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  /** A new saved version of the plan came back from the server (for example after furnishing). */
  onPlan: (plan: FloorPlan) => void;
  /** The person edited the layout here (for example removed a piece); it needs confirming to save. */
  onEdit: (layout: Layout) => void;
};

const label = (type: string) => type.replace(/_/g, " ");

export function FurnishPanel({ plan, layout, dirty, selectedId, onSelect, onPlan, onEdit }: Props) {
  const roomId = layout.rooms.some((r) => r.id === selectedId) ? selectedId! : (layout.rooms[0]?.id ?? "");
  const room = layout.rooms.find((r) => r.id === roomId);
  const pieces = (layout.furniture ?? []).filter((f) => f.room === roomId);

  const [library, setLibrary] = useState<StyleLibrary | null>(null);
  const [mode, setMode] = useState<Mode>("interior");
  const [styleKey, setStyleKey] = useState("");
  const [check, setCheck] = useState<RoomCheck | null>(null);
  const [pieceId, setPieceId] = useState<string | null>(null);
  const [render, setRender] = useState<RoomRender | null>(null);
  const [busy, setBusy] = useState<"furnish" | "render" | "hall" | null>(null);
  const [message, setMessage] = useState<{ text: string; error?: boolean } | null>(null);

  const ready = plan.confirmed && !dirty;
  const styleList = library?.[mode] ?? [];
  const style = styleList.find((s) => s.key === styleKey);

  useEffect(() => {
    getStyles()
      .then(setLibrary)
      .catch((err: unknown) =>
        setMessage({ text: err instanceof ApiError ? err.message : "The styles could not be loaded.", error: true }),
      );
  }, []);

  useEffect(() => {
    if (styleList.length > 0 && !styleList.some((s) => s.key === styleKey)) setStyleKey(styleList[0].key);
  }, [styleList, styleKey]);

  // A room that follows a design starts in that design's mode and style, so the top-down picture matches it.
  const chosen = plan.placed_from?.[roomId];
  const chosenDesign = chosen ? plan.photos?.flatMap((p) => p.designs).find((d) => d.id === chosen.design) : undefined;
  useEffect(() => {
    if (!chosenDesign) return;
    setMode(chosenDesign.mode as Mode);
    setStyleKey(chosenDesign.style);
  }, [chosenDesign?.id]);

  // A different room starts clean; a new saved version only makes the old styled picture out of date.
  useEffect(() => {
    setCheck(null);
    setPieceId(null);
  }, [roomId]);
  useEffect(() => setRender(null), [roomId, plan.updated_at]);

  // Check the room as it is on screen, a moment after each change. It's free and saves nothing.
  useEffect(() => {
    if (!roomId) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      checkRoom(plan.id, roomId, layout)
        .then((r) => !cancelled && setCheck(r))
        .catch(() => undefined);
    }, 350);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [plan.id, roomId, layout]);

  async function suggest() {
    if (!style) return;
    setBusy("furnish");
    setMessage(null);
    try {
      const result = await furnishRoom(plan.id, roomId, style.name);
      onPlan(result);
      setPieceId(null);
      setMessage({
        text: result.issues.length
          ? "Furniture suggested, with a few problems to look at below."
          : "Furniture suggested, and it passes every layout check.",
      });
    } catch (err) {
      setMessage({ text: err instanceof ApiError ? err.message : "The furniture could not be suggested.", error: true });
    } finally {
      setBusy(null);
    }
  }

  async function styled() {
    if (!style) return;
    setBusy("render");
    setMessage(null);
    try {
      setRender(await renderRoom(plan.id, roomId, mode, style.key));
    } catch (err) {
      setMessage({ text: err instanceof ApiError ? err.message : "The picture could not be made.", error: true });
    } finally {
      setBusy(null);
    }
  }

  function setPieces(next: Furniture[]) {
    onEdit({ ...layout, furniture: [...(layout.furniture ?? []).filter((f) => f.room !== roomId), ...next] });
  }

  function removePiece(id: string) {
    if (id === pieceId) setPieceId(null);
    setPieces(pieces.filter((f) => f.id !== id));
  }

  function addPiece(type: string) {
    const t = NEW_PIECES.find((n) => n.type === type);
    if (!t || !room) return;
    const w = Math.min(t.w, room.w);
    const d = Math.min(t.d, room.d);
    const piece: Furniture = {
      id: `${t.type}-${Date.now().toString(36)}`, room: room.id, type: t.type, name: t.name, w, d,
      x: Math.round(((room.w - w) / 2) * 100) / 100, z: Math.round(((room.d - d) / 2) * 100) / 100, rotation: 0,
    };
    setPieces([...pieces, piece]);
    setPieceId(piece.id);
  }

  const [opening, setOpening] = useState<OpeningRef | null>(null);
  useEffect(() => setOpening(null), [roomId]);

  const OPPOSITE: Record<Wall, Wall> = { n: "s", s: "n", w: "e", e: "w" };
  const WALL_NAMES: Record<Wall, string> = { n: "top", s: "bottom", w: "left", e: "right" };
  const wallLength = (wall: Wall) => (room && (wall === "n" || wall === "s") ? room.w : (room?.d ?? 0));

  /** Move, resize or remove a door or window of this room, keeping it fully on its wall. */
  function editOpening(ref: OpeningRef, patch: { offset?: number; width?: number; remove?: boolean }) {
    if (!room || !check) return;
    const round = (n: number) => Math.round(n * 100) / 100;
    if (ref.kind === "window") {
      const current = check.windows.find((w) => w.index === ref.index);
      const list = layout.windows ?? [];
      if (!current || !list[ref.index]) return;
      if (patch.remove) {
        onEdit({ ...layout, windows: list.filter((_, i) => i !== ref.index) });
        return;
      }
      const width = round(Math.min(Math.max(patch.width ?? current.width, 0.3), wallLength(current.wall)));
      const offset = round(Math.min(Math.max(patch.offset ?? current.offset, width / 2), wallLength(current.wall) - width / 2));
      onEdit({ ...layout, windows: list.map((w, i) => (i === ref.index ? { ...w, offset, width } : w)) });
      setCheck((c) => c && { ...c, windows: c.windows.map((w) => (w.index === ref.index ? { ...w, offset, width } : w)) });
      return;
    }
    const current = check.doors.find((d) => d.index === ref.index);
    const door = layout.doors[ref.index];
    if (!current || !door || patch.remove) return;
    const width = round(Math.min(Math.max(patch.width ?? current.width, 0.6), Math.min(3.5, wallLength(current.wall))));
    const offset = round(Math.min(Math.max(patch.offset ?? current.offset, width / 2), wallLength(current.wall) - width / 2));
    let next = { ...door, wall: current.wall as Wall, offset, width };
    if (door.a !== room.id) {
      // The door's position is stored from the other room's side, so convert: opposite wall, and the same spot in
      // that room's own coordinates.
      const a = layout.rooms.find((r) => r.id === door.a);
      if (!a) return;
      const alongX = current.wall === "n" || current.wall === "s";
      const world = (alongX ? room.x : room.z) + offset;
      next = { ...door, wall: OPPOSITE[current.wall], offset: round(world - (alongX ? a.x : a.z)), width };
    }
    onEdit({ ...layout, doors: layout.doors.map((d, i) => (i === ref.index ? next : d)) });
    setCheck((c) => c && { ...c, doors: c.doors.map((d) => (d.index === ref.index ? { ...d, offset, width } : d)) });
  }

  function addWindow(wall: Wall) {
    if (!room) return;
    const width = Math.min(1.2, wallLength(wall));
    const fresh = { floor: room.floor, room: room.id, wall, offset: Math.round((wallLength(wall) / 2) * 100) / 100, width };
    const list = layout.windows ?? [];
    onEdit({ ...layout, windows: [...list, fresh] });
    setOpening({ kind: "window", index: list.length });
  }

  const pickedOpening = opening
    ? (opening.kind === "door" ? check?.doors : check?.windows)?.find((o) => o.index === opening.index) ?? null
    : null;

  const [hall, setHall] = useState<{ guests: number; arrangement: EventArrangement; seats: number; stage: boolean }>({
    guests: 100, arrangement: "rounds", seats: 10, stage: true,
  });

  async function layHall() {
    setBusy("hall");
    setMessage(null);
    try {
      const result = await eventLayout(plan.id, roomId, hall);
      onPlan(result);
      setPieceId(null);
      setMessage({
        text: result.notes.length ? result.notes.join(" ") : `Seats ${result.seated} of ${result.guests} guests.`,
        error: result.seated < result.guests,
      });
    } catch (err) {
      setMessage({ text: err instanceof ApiError ? err.message : "The hall could not be laid out.", error: true });
    } finally {
      setBusy(null);
    }
  }

  const picked = pieces.find((f) => f.id === pieceId) ?? null;
  const issues = check?.issues ?? [];

  if (!room) return <p className="muted">Add a room in the Check layout tab first.</p>;

  return (
    <div className={styles.furnish}>
      {!ready && (
        <p className="field__help" role="status">
          {dirty ? "You have unsaved changes." : "This layout hasn't been checked yet."} Press Confirm layout below to save
          them. Suggesting furniture and making the styled picture need a saved layout.
        </p>
      )}

      <div className={styles.furnishControls}>
        <label className="field">
          <span className="field__label">Room</span>
          <select value={roomId} onChange={(e) => onSelect(e.target.value)} disabled={busy !== null}>
            {layout.rooms.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} ({r.w} × {r.d} m)
              </option>
            ))}
          </select>
        </label>
        <ModeToggle value={mode} disabled={busy !== null} onChange={setMode} />
      </div>

      <StylePicker styles={styleList} value={styleKey} disabled={busy !== null} onChange={setStyleKey} />

      <div className={styles.furnishGrid}>
        <figure className={styles.picture}>
          <RoomEditor
            room={room}
            pieces={pieces}
            openings={check}
            issues={issues}
            selectedId={pieceId}
            onSelect={setPieceId}
            onChange={setPieces}
            opening={opening}
            onOpening={setOpening}
            onOpeningChange={editOpening}
          />
          <figcaption className="muted">
            Drawn exactly from your layout. Drag a piece to move it (hold Alt to skip snapping). Select one and press R to
            turn it, or Delete to remove it. Doors (brown) and windows (blue) can be dragged along their wall too. Press Confirm layout to keep your changes.
          </figcaption>
        </figure>

        <figure className={styles.picture}>
          {render ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={fileUrl(render.image_url)} alt={`${room.name} styled, seen from above`} />
          ) : (
            <div className={styles.placeholder}>The styled picture appears here.</div>
          )}
          <figcaption className="muted">
            {render
              ? `Made by ${render.provider} in ${render.seconds}s. The AI can move things, so check it against the drawing.`
              : chosenDesign
                ? "An AI draws this from the plan and from the room design you're using, so colours and furniture follow it."
                : "An AI dresses the drawing in the chosen style. Use a room design on the Rooms tab to make it match."}
          </figcaption>
        </figure>
      </div>

      <div className={styles.pieceTools}>
        <label className="field">
          <span className="field__label">Add a piece</span>
          <select value="" onChange={(e) => e.target.value && addPiece(e.target.value)}>
            <option value="">Choose…</option>
            {NEW_PIECES.map((n) => (
              <option key={n.type} value={n.type}>
                {n.name}
              </option>
            ))}
          </select>
        </label>
        <span className="muted">{picked ? `Selected: ${picked.name || label(picked.type)}` : "Click a piece to select it."}</span>
        <button type="button" className="secondary" disabled={!picked} onClick={() => picked && setPieces(pieces.map((f) => (f.id === picked.id ? turnPiece(f, room) : f)))}>
          Turn 90°
        </button>
        <button type="button" className="text-button" disabled={!picked} onClick={() => picked && removePiece(picked.id)}>
          Remove
        </button>
      </div>

      <div className={styles.pieceTools}>
        <label className="field">
          <span className="field__label">Add a window</span>
          <select value="" onChange={(e) => e.target.value && addWindow(e.target.value as Wall)}>
            <option value="">Choose a wall…</option>
            {(["n", "e", "s", "w"] as Wall[]).map((w) => (
              <option key={w} value={w}>
                {WALL_NAMES[w]} wall
              </option>
            ))}
          </select>
        </label>
        <span className="muted">
          {pickedOpening && opening
            ? `Selected: ${opening.kind} on the ${WALL_NAMES[pickedOpening.wall]} wall, ${pickedOpening.width.toFixed(2)} m wide`
            : "Click a door or window to select it, then drag it or use the arrow keys."}
        </span>
        <button type="button" className="secondary" disabled={!opening || !pickedOpening} onClick={() => opening && pickedOpening && editOpening(opening, { width: pickedOpening.width + 0.1 })}>
          Wider
        </button>
        <button type="button" className="secondary" disabled={!opening || !pickedOpening} onClick={() => opening && pickedOpening && editOpening(opening, { width: pickedOpening.width - 0.1 })}>
          Narrower
        </button>
        <button type="button" className="text-button" disabled={opening?.kind !== "window"} onClick={() => opening && editOpening(opening, { remove: true })}>
          Remove window
        </button>
      </div>

      <details className={styles.pieceTools}>
        <summary>Event hall layout</summary>
        <p className="muted">Fill this room with tables or rows for a number of guests. It is instant and free, and it replaces the furniture in this room.</p>
        <label className="field">
          <span className="field__label">Guests</span>
          <input type="number" min={1} max={2000} value={hall.guests} onChange={(e) => setHall({ ...hall, guests: Number(e.target.value) })} />
        </label>
        <label className="field">
          <span className="field__label">Arrangement</span>
          <select value={hall.arrangement} onChange={(e) => setHall({ ...hall, arrangement: e.target.value as EventArrangement })}>
            {(Object.keys(ARRANGEMENT_LABELS) as EventArrangement[]).map((k) => (
              <option key={k} value={k}>
                {ARRANGEMENT_LABELS[k]}
              </option>
            ))}
          </select>
        </label>
        {(hall.arrangement === "rounds" || hall.arrangement === "banquet") && (
          <label className="field">
            <span className="field__label">Seats per table</span>
            <input type="number" min={4} max={14} value={hall.seats} onChange={(e) => setHall({ ...hall, seats: Number(e.target.value) })} />
          </label>
        )}
        {hall.arrangement !== "church" && (
          <label className="field">
            <input type="checkbox" checked={hall.stage} onChange={(e) => setHall({ ...hall, stage: e.target.checked })} /> Include a stage
          </label>
        )}
        <button type="button" className="secondary" disabled={!ready || busy !== null || hall.guests < 1} onClick={layHall}>
          {busy === "hall" ? "Laying out…" : "Lay out the hall"}
        </button>
      </details>

      <div className={styles.actions}>
        <button type="button" className="primary" disabled={!ready || !style || busy !== null} onClick={suggest}>
          {busy === "furnish" ? "Suggesting…" : pieces.length ? "Suggest furniture again" : "Suggest furniture"}
        </button>
        <button
          type="button"
          className="secondary"
          disabled={!ready || !style || pieces.length === 0 || busy !== null}
          onClick={styled}
        >
          {busy === "render" ? "Making the picture…" : "Make styled picture"}
        </button>
        {render && (
          <button type="button" className="text-button" onClick={() => downloadImage(fileUrl(render.image_url), `${room.name}-top-down.png`)}>
            Download
          </button>
        )}
      </div>
      <p className="muted">Suggesting furniture and making the styled picture each use credits (see the price list on the Credits page). Both are refunded if they fail.</p>

      {ready && (plan.layout.furniture?.length ?? 0) > 0 && <QuotePanel key={`plan-quote-${plan.id}-${plan.updated_at}`} plan designId={plan.id} disabled={busy !== null} />}

      {message && (
        <p className={message.error ? "field__help is-error" : "muted"} role={message.error ? "alert" : "status"}>
          {message.text}
        </p>
      )}

      {issues.length > 0 && (
        <div className={styles.issues} role="status">
          <h3>Worth checking</h3>
          <p className="muted">Pieces with a problem have a red outline in the drawing.</p>
          <ul>
            {issues.map((issue, i) => (
              <li key={i}>{issue.message}</li>
            ))}
          </ul>
        </div>
      )}

      {pieces.length > 0 && (
        <div className={styles.tableWrap}>
          <table className={styles.rooms}>
            <caption className="visually-hidden">Furniture in {room.name}, sizes in metres</caption>
            <thead>
              <tr>
                <th scope="col">Piece</th>
                <th scope="col">Size</th>
                <th scope="col">
                  <span className="visually-hidden">Remove</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {pieces.map((f) => (
                <tr key={f.id} aria-selected={f.id === pieceId} onClick={() => setPieceId(f.id)} style={f.id === pieceId ? { background: "rgba(31,111,178,0.08)" } : undefined}>
                  <td>{f.name || label(f.type)}</td>
                  <td>
                    {f.w} × {f.d} m
                  </td>
                  <td>
                    <button type="button" className="text-button" onClick={() => removePiece(f.id)} aria-label={`Remove ${f.name || label(f.type)}`}>
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
