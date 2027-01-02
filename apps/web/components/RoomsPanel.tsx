"use client";

import { useEffect, useState } from "react";
import { CompareSlider } from "@/components/CompareSlider";
import { ModeToggle } from "@/components/ModeToggle";
import { TourPanel } from "@/components/TourPanel";
import { ApiError, fileUrl, getStyles, MAX_UPLOAD_MB, type Mode, type StyleLibrary } from "@/lib/api";
import {
  deleteRoomPhoto, designRoomPhoto,
  placeFromDesign, uploadRoomPhoto, type FloorPlan, type RoomPhoto,
} from "@/lib/floorplans";
import styles from "@/app/floorplans/floorplans.module.css";

type Props = {
  plan: FloorPlan;
  /** The layout has unsaved changes, so the rooms listed here are the last saved ones. */
  dirty?: boolean;
  /** A new saved version of the plan came back from the server. */
  onPlan: (plan: FloorPlan) => void;
  /** Furniture from a design was placed on the plan; show that room on the Furnish tab. */
  onPlaced?: (roomId: string) => void;
};

const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

export function RoomsPanel({ plan, dirty = false, onPlan, onPlaced }: Props) {
  const rooms = plan.layout.rooms;
  const photos = plan.photos ?? [];
  const floorName = (floor: number) => plan.layout.floors[floor] ?? `Floor ${floor + 1}`;

  const [roomId, setRoomId] = useState(rooms[0]?.id ?? "");
  const [library, setLibrary] = useState<StyleLibrary | null>(null);
  const [mode, setMode] = useState<Mode>("interior");
  const [styleKey, setStyleKey] = useState("");
  const [variations, setVariations] = useState(1);
  const [autoMatch, setAutoMatch] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<{ text: string; error?: boolean } | null>(null);

  const styleList = library?.[mode] ?? [];
  const groups = Array.from(new Set(styleList.map((s) => s.group)));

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

  useEffect(() => {
    if (!rooms.some((r) => r.id === roomId)) setRoomId(rooms[0]?.id ?? "");
  }, [rooms, roomId]);

  const fail = (err: unknown, fallback: string) =>
    setMessage({ text: err instanceof ApiError ? err.message : fallback, error: true });

  async function addPhotos(files: FileList | null) {
    if (!files || !files.length || !roomId) return;
    setBusy("upload");
    setMessage(null);
    let latest: FloorPlan | null = null;
    let added = 0;
    try {
      for (const file of Array.from(files)) {
        if (!ACCEPTED.includes(file.type)) throw new ApiError(`${file.name} isn't a JPEG, PNG or WebP photo.`, 0);
        if (file.size > MAX_UPLOAD_MB * 1024 * 1024) throw new ApiError(`${file.name} is over ${MAX_UPLOAD_MB} MB.`, 0);
        latest = await uploadRoomPhoto(plan.id, roomId, file);
        added += 1;
      }
    } catch (err) {
      fail(err, "The photo could not be added.");
    } finally {
      if (latest) onPlan(latest);
      if (added) setMessage({ text: added === 1 ? "Photo added." : `${added} photos added.` });
      setBusy(null);
    }
  }

  async function removePhoto(photo: RoomPhoto) {
    if (!window.confirm("Remove this photo from the plan? Designs already made from it stay in Projects.")) return;
    setBusy(photo.id);
    setMessage(null);
    try {
      onPlan(await deleteRoomPhoto(plan.id, photo.id));
    } catch (err) {
      fail(err, "The photo could not be removed.");
    } finally {
      setBusy(null);
    }
  }

  async function design(photo: RoomPhoto) {
    if (!styleKey) return;
    setBusy(photo.id);
    setMessage(null);
    try {
      const result = await designRoomPhoto(plan.id, photo.id, { mode, style: styleKey, variations });
      onPlan(result);
      const made = result.photos?.find((p) => p.id === photo.id)?.designs;
      // With a single new option there is nothing to choose, so the plan can follow it straight away.
      if (autoMatch && variations === 1 && !dirty && made?.length && !result.failed) {
        await place(photo, made[made.length - 1].id);
        return;
      }
      setMessage({
        text: result.failed
          ? `${variations - result.failed} of ${variations} options were made. The rest were refunded.`
          : "Design ready below. Press Use this design to update the plan.",
      });
    } catch (err) {
      fail(err, "The design could not be made.");
    } finally {
      setBusy(null);
    }
  }

  async function place(photo: RoomPhoto, designId: string) {
    setBusy(designId);
    setMessage(null);
    try {
      const result = await placeFromDesign(plan.id, photo.id, designId);
      onPlan(result);
      onPlaced?.(result.room);
    } catch (err) {
      fail(err, "The furniture could not be placed on the plan.");
    } finally {
      setBusy(null);
    }
  }

  if (!rooms.length) return <p className="muted">Add rooms in the Check layout tab first, then come back to add photos.</p>;

  const known = new Set(rooms.map((r) => r.id));
  const orphans = photos.filter((p) => !known.has(p.room));

  const card = (photo: RoomPhoto) => (
    <li key={photo.id} className={styles.photoCard}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={fileUrl(photo.url)} alt="Room photo" className={styles.photoThumb} />
      <div className={styles.photoActions}>
        <button type="button" className="primary" disabled={busy !== null || !styleKey || !known.has(photo.room)} onClick={() => design(photo)}>
          {busy === photo.id ? "Designing…" : photo.designs.length ? "Design again" : "Design this room"}
        </button>
        <button type="button" className="text-button" disabled={busy !== null} onClick={() => removePhoto(photo)}>
          Remove photo
        </button>
      </div>
      {photo.designs.length > 0 && (
        <ul className={styles.designGrid}>
          {photo.designs.map((d) => (
            <li key={d.id}>
              <CompareSlider before={fileUrl(d.original_url)} after={fileUrl(d.image_url)} afterAlt={`${d.style} design`} />
              <p className="muted">
                {d.style.replace(/_/g, " ")}
                {d.variant ? ` · option ${d.variant}` : ""}
                {plan.placed_from?.[photo.room]?.design === d.id ? " · on the plan now" : ""}
              </p>
              <button type="button" className="secondary" disabled={busy !== null || dirty || !known.has(photo.room)} onClick={() => place(photo, d.id)}>
                {busy === d.id ? "Updating the plan…" : "Use this design on the plan (uses credits)"}
              </button>
            </li>
          ))}
        </ul>
      )}
    </li>
  );

  return (
    <div className={styles.roomsPanel}>
      <p className="muted">
        Add a photo of each space and choose which room of the plan it is. Designs use that room&apos;s type and size from
        the plan, and they also appear in Projects.
      </p>

      {dirty && (
        <p className="field__help" role="status">
          You have unsaved layout changes. The rooms below are the last saved ones; press Confirm layout to update them.
        </p>
      )}

      <div className={styles.furnishControls}>
        <label className="field">
          <span className="field__label">Photo is of</span>
          <select value={roomId} onChange={(e) => setRoomId(e.target.value)} disabled={busy !== null}>
            {rooms.map((r) => (
              <option key={r.id} value={r.id}>
                {floorName(r.floor)} · {r.name}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="field__label">Choose photos</span>
          <input
            type="file" accept={ACCEPTED.join(",")} multiple disabled={busy !== null}
            onChange={(e) => {
              void addPhotos(e.target.files);
              e.target.value = "";
            }}
          />
        </label>
        {busy === "upload" && <span className="muted">Adding…</span>}
      </div>

      <div className={styles.furnishControls}>
        <ModeToggle value={mode} disabled={busy !== null} onChange={setMode} />
        <label className="field">
          <span className="field__label">Style</span>
          <select value={styleKey} onChange={(e) => setStyleKey(e.target.value)} disabled={busy !== null}>
            {groups.map((g) => (
              <optgroup key={g} label={g}>
                {styleList.filter((s) => s.group === g).map((s) => (
                  <option key={s.key} value={s.key}>
                    {s.name}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="field__label">Options</span>
          <select value={variations} onChange={(e) => setVariations(Number(e.target.value))} disabled={busy !== null}>
            {[1, 2, 3].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label>
        <input type="checkbox" checked={autoMatch} onChange={(e) => setAutoMatch(e.target.checked)} /> Update the plan to
        match the new design (when making one option; uses extra credits)
      </label>
      <p className="muted">Each option uses credits. Options that fail are refunded.</p>

      {message && (
        <p className={message.error ? "field__help is-error" : "muted"} role={message.error ? "alert" : "status"}>
          {message.text}
        </p>
      )}

      {rooms.map((r) => {
        const mine = photos.filter((p) => p.room === r.id);
        return (
          <section key={r.id} className={styles.roomCard} aria-label={r.name}>
            <h3>
              {r.name} <span className="muted">{floorName(r.floor)} · {r.w} × {r.d} m</span>
            </h3>
            {mine.length ? <ul className={styles.photoGrid}>{mine.map(card)}</ul> : <p className="muted">No photo yet.</p>}
          </section>
        );
      })}

      <TourPanel plan={plan} />

      {orphans.length > 0 && (
        <section className={styles.roomCard} aria-label="Photos without a room">
          <h3>Photos whose room is no longer in the plan</h3>
          <ul className={styles.photoGrid}>{orphans.map(card)}</ul>
        </section>
      )}
    </div>
  );
}
