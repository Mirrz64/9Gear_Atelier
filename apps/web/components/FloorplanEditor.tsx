"use client";

import { useEffect, useState } from "react";
import { PlanCanvas, type Underlay } from "@/components/PlanCanvas";
import styles from "@/app/floorplans/floorplans.module.css";
import {
  findIssues,
  KIND_COLOURS,
  KIND_LABELS,
  newRoom,
  ROOM_KINDS,
  type Layout,
  type Room,
  type RoomKind,
} from "@/lib/floorplans";

type Props = {
  layout: Layout;
  onChange: (layout: Layout) => void;
  selectedId: string | null;
  onSelect: (roomId: string | null) => void;
  /** The uploaded plan, shown underneath the rooms so they can be traced. */
  planImage?: string | null;
};

/** A number box that lets people type freely ("4.", "") and only commits real numbers. */
function NumberField({
  value,
  onCommit,
  label,
  min = 0,
  max = 80,
}: {
  value: number;
  onCommit: (n: number) => void;
  label: string;
  min?: number;
  max?: number;
}) {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  return (
    <input
      className={styles.num}
      inputMode="decimal"
      aria-label={label}
      value={text}
      onChange={(e) => {
        setText(e.target.value);
        const n = Number(e.target.value);
        if (e.target.value.trim() !== "" && Number.isFinite(n) && n >= min && n <= max) {
          onCommit(Math.round(n * 100) / 100);
        }
      }}
      onBlur={() => setText(String(value))}
    />
  );
}

/** Turning the picture on puts it roughly under the rooms, at a width the person can then adjust. */
function startUnderlay(u: Underlay, rooms: Room[], show: boolean): Underlay {
  if (!show || u.show) return { ...u, show };
  if (!rooms.length) return { ...u, show, x: 0, z: 0, w: 12 };
  const x0 = Math.min(...rooms.map((r) => r.x));
  const z0 = Math.min(...rooms.map((r) => r.z));
  const x1 = Math.max(...rooms.map((r) => r.x + r.w));
  return { ...u, show, x: Math.round(x0 * 100) / 100, z: Math.round(z0 * 100) / 100, w: Math.round((x1 - x0) * 1.2 * 100) / 100 };
}

export function FloorplanEditor({ layout, onChange, selectedId, onSelect, planImage = null }: Props) {
  const [floor, setFloor] = useState(0);
  const [wholePicture, setWholePicture] = useState(false);
  const [underlay, setUnderlay] = useState<Underlay>({ show: false, opacity: 0.5, mode: "rooms", x: 0, z: 0, w: 10 });
  const rooms = layout.rooms.filter((r) => r.floor === floor);
  const issues = findIssues(layout);

  useEffect(() => {
    const room = layout.rooms.find((r) => r.id === selectedId);
    if (room && room.floor !== floor) setFloor(room.floor);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  useEffect(() => {
    if (floor >= layout.floors.length) setFloor(0);
  }, [floor, layout.floors.length]);

  const update = (id: string, patch: Partial<Room>) =>
    onChange({ ...layout, rooms: layout.rooms.map((r) => (r.id === id ? { ...r, ...patch } : r)) });

  const remove = (id: string) => {
    onChange({
      ...layout,
      rooms: layout.rooms.filter((r) => r.id !== id),
      doors: layout.doors.filter((d) => d.a !== id && d.b !== id),
    });
    if (selectedId === id) onSelect(null);
  };

  const add = () => {
    const room = newRoom(layout, floor);
    onChange({ ...layout, rooms: [...layout.rooms, room] });
    onSelect(room.id);
  };

  return (
    <div className={styles.editor}>
      {layout.floors.length > 1 && (
        <div className={styles.seg} role="group" aria-label="Floor">
          {layout.floors.map((name, i) => (
            <button key={i} type="button" aria-pressed={floor === i} onClick={() => setFloor(i)}>
              {name}
            </button>
          ))}
        </div>
      )}

      {rooms.length === 0 && <p className="muted">No rooms on this floor yet. Use Add a room below.</p>}
      <PlanCanvas
        rooms={rooms}
        selectedId={selectedId}
        onSelect={onSelect}
        onChange={(id, patch) => update(id, patch)}
        imageUrl={planImage}
        underlay={underlay}
        onUnderlay={setUnderlay}
        wholePicture={wholePicture}
      />
      <p className="muted">
        Drag a room to move it and drag the square handles to resize it. Edges jump onto neighbouring rooms so walls line up.
        Select a room and use the arrow keys to nudge it.
      </p>

      {planImage && (
        <fieldset className={styles.underlay}>
          <legend>Trace over your plan</legend>
          <label className={styles.check}>
            <input type="checkbox" checked={underlay.show} onChange={(e) => setUnderlay(startUnderlay(underlay, rooms, e.target.checked))} />
            Show my plan picture underneath
          </label>
          {underlay.show && (
            <>
              <div className={styles.seg} role="group" aria-label="What dragging does">
                <button type="button" aria-pressed={underlay.mode === "rooms"} onClick={() => setUnderlay({ ...underlay, mode: "rooms" })}>
                  Move rooms
                </button>
                <button type="button" aria-pressed={underlay.mode === "picture"} onClick={() => setUnderlay({ ...underlay, mode: "picture" })}>
                  Move picture
                </button>
              </div>
              <label className={styles.ceiling}>
                Picture width (m)
                <NumberField label="Picture width, metres" value={underlay.w} min={1} max={200} onCommit={(w) => setUnderlay({ ...underlay, w })} />
              </label>
              <label className={styles.ceiling}>
                See-through
                <input
                  type="range" min={0.1} max={1} step={0.05} value={underlay.opacity}
                  aria-label="How visible the plan picture is"
                  onChange={(e) => setUnderlay({ ...underlay, opacity: Number(e.target.value) })}
                />
              </label>
              <label className={styles.check}>
                <input type="checkbox" checked={wholePicture} onChange={(e) => setWholePicture(e.target.checked)} />
                Zoom out to the whole picture
              </label>
              <p className="muted">
                Pick Move picture and drag it until the plan sits under your rooms, and change the width until the printed
                sizes match. Then switch back to Move rooms and drag each room onto its place in the picture.
              </p>
            </>
          )}
        </fieldset>
      )}

      {issues.length > 0 && (
        <div className={styles.issues} role="status">
          <h3>Worth checking</h3>
          <ul>
            {issues.map((issue, i) => (
              <li key={i}>
                <button type="button" className="text-button" onClick={() => onSelect(issue.roomId)}>
                  {issue.message}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className={styles.tableWrap}>
        <table className={styles.rooms}>
          <caption className="visually-hidden">Rooms on the {layout.floors[floor]?.toLowerCase()}, sizes in metres</caption>
          <thead>
            <tr>
              <th scope="col">Room</th>
              <th scope="col">Type</th>
              <th scope="col">From left</th>
              <th scope="col">From top</th>
              <th scope="col">Width</th>
              <th scope="col">Depth</th>
              <th scope="col">
                <span className="visually-hidden">Remove</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rooms.map((r) => (
              <tr
                key={r.id}
                className={r.id === selectedId ? styles.rowSelected : undefined}
                onFocus={() => r.id !== selectedId && onSelect(r.id)}
              >
                <td>
                  <input
                    className={styles.name}
                    aria-label="Room name"
                    value={r.name}
                    maxLength={60}
                    onChange={(e) => update(r.id, { name: e.target.value })}
                  />
                  {r.dims_label && <span className={styles.printed}>Plan says {r.dims_label}</span>}
                </td>
                <td>
                  <select
                    aria-label="Room type"
                    value={r.kind}
                    onChange={(e) => update(r.id, { kind: e.target.value as RoomKind })}
                  >
                    {ROOM_KINDS.map((k) => (
                      <option key={k} value={k}>
                        {KIND_LABELS[k]}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  <NumberField label="Distance from left, metres" value={r.x} min={-80} onCommit={(x) => update(r.id, { x })} />
                </td>
                <td>
                  <NumberField label="Distance from top, metres" value={r.z} min={-80} onCommit={(z) => update(r.id, { z })} />
                </td>
                <td>
                  <NumberField label="Width, metres" value={r.w} min={0.3} onCommit={(w) => update(r.id, { w })} />
                </td>
                <td>
                  <NumberField label="Depth, metres" value={r.d} min={0.3} onCommit={(d) => update(r.id, { d })} />
                </td>
                <td>
                  <button type="button" className="text-button" onClick={() => remove(r.id)} aria-label={`Remove ${r.name}`}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className={styles.editorFoot}>
        <button type="button" className="secondary" onClick={add}>
          Add a room
        </button>
        <label className={styles.ceiling}>
          Ceiling height (m)
          <NumberField
            label="Ceiling height, metres"
            value={layout.ceiling_height}
            min={2}
            max={6}
            onCommit={(ceiling_height) => onChange({ ...layout, ceiling_height })}
          />
        </label>
      </div>
      {layout.notes && <p className="muted">From the plan reading: {layout.notes}</p>}
    </div>
  );
}
