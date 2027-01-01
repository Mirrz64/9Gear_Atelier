"use client";

import { useEffect, useState } from "react";
import { StylePicker } from "@/components/StylePicker";
import { ModeToggle } from "@/components/ModeToggle";
import { ApiError, downloadImage, fileUrl, getStyles, type Mode, type StyleLibrary } from "@/lib/api";
import {
  drawSketch, furnishRoom, renderRoom, type FloorPlan, type Layout, type RoomIssue, type RoomRender,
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
  const [sketchUrl, setSketchUrl] = useState<string | null>(null);
  const [issues, setIssues] = useState<RoomIssue[] | null>(null);
  const [render, setRender] = useState<RoomRender | null>(null);
  const [busy, setBusy] = useState<"furnish" | "render" | null>(null);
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

  // A different room starts clean; a new saved version only makes the old styled picture out of date.
  useEffect(() => setIssues(null), [roomId]);
  useEffect(() => setRender(null), [roomId, plan.updated_at]);

  // Redraw the room from above whenever the saved layout or the chosen room changes. It's free.
  useEffect(() => {
    if (!ready || !roomId) {
      setSketchUrl(null);
      return;
    }
    let cancelled = false;
    drawSketch(plan.id, roomId)
      .then((r) => !cancelled && setSketchUrl(r.sketch_url))
      .catch(() => !cancelled && setSketchUrl(null));
    return () => {
      cancelled = true;
    };
  }, [plan.id, plan.updated_at, roomId, ready]);

  async function suggest() {
    if (!style) return;
    setBusy("furnish");
    setMessage(null);
    try {
      const result = await furnishRoom(plan.id, roomId, style.name);
      onPlan(result);
      setIssues(result.issues);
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

  function removePiece(id: string) {
    onEdit({ ...layout, furniture: (layout.furniture ?? []).filter((f) => f.id !== id) });
  }

  if (!room) return <p className="muted">Add a room in the Check layout tab first.</p>;

  return (
    <div className={styles.furnish}>
      {!ready && (
        <p className="field__help" role="status">
          {dirty ? "You have unsaved changes." : "This layout hasn't been checked yet."} Confirm the layout below first, so
          the furniture is placed in rooms of the right size.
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
          {sketchUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={fileUrl(sketchUrl)} alt={`${room.name} drawn from above`} />
          ) : (
            <div className={styles.placeholder}>{ready ? "Drawing the room…" : "The drawing appears once the layout is confirmed."}</div>
          )}
          <figcaption className="muted">Drawn exactly from your layout. This is the measured version.</figcaption>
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
              : "An AI dresses the drawing in the chosen style."}
          </figcaption>
        </figure>
      </div>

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
      <p className="muted">Suggesting furniture and making the styled picture each use credits (2 by default). Both are refunded if they fail.</p>

      {message && (
        <p className={message.error ? "field__help is-error" : "muted"} role={message.error ? "alert" : "status"}>
          {message.text}
        </p>
      )}

      {issues && issues.length > 0 && (
        <div className={styles.issues} role="status">
          <h3>Worth checking</h3>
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
                <tr key={f.id}>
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
