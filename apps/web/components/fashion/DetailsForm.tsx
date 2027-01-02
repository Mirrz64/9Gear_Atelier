"use client";

import { useState } from "react";
import styles from "@/app/fashion/fashion.module.css";
import { label, message, updateProfile, type Measurement, type Profile, type SizeKey } from "@/lib/fashion";

const MEASUREMENTS: Measurement[] = ["height", "chest", "waist", "hips", "shoulder", "inseam"];
const SIZES: SizeKey[] = ["top", "bottom", "dress", "shoe"];

/** Body measurements, usual sizes and taste. */
export function DetailsForm({ profile, onSaved }: { profile: Profile; onSaved: (p: Profile) => void }) {
  const [draft, setDraft] = useState(profile);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ text: string; error?: boolean } | null>(null);

  const change = (next: Partial<Profile>) => {
    setDraft({ ...draft, ...next });
    setNote(null);
  };

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      onSaved(await updateProfile(profile.id, draft));
      setNote({ text: "Saved." });
    } catch (err) {
      setNote({ text: message(err), error: true });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className={styles.card} onSubmit={save}>
      <h2 className={styles.heading}>Measurements and sizes</h2>
      <p className="muted">Fill in what you know. Measurements are in centimetres and help with size advice.</p>
      <div className={styles.fields}>
        <label>
          Name
          <input required maxLength={60} value={draft.name} onChange={(e) => change({ name: e.target.value })} />
        </label>
        <label>
          Clothes to suggest
          <select value={draft.range} onChange={(e) => change({ range: e.target.value })}>
            {["womenswear", "menswear", "both"].map((r) => (
              <option key={r} value={r}>
                {label(r)}
              </option>
            ))}
          </select>
        </label>
        {MEASUREMENTS.map((key) => (
          <label key={key}>
            {label(key)} (cm)
            <input
              type="number"
              inputMode="decimal"
              step="0.1"
              value={draft.measurements[key] ?? ""}
              onChange={(e) => change({ measurements: { ...draft.measurements, [key]: e.target.value } })}
            />
          </label>
        ))}
        {SIZES.map((key) => (
          <label key={key}>
            {label(key)} size
            <input
              maxLength={12}
              value={draft.sizes[key] ?? ""}
              onChange={(e) => change({ sizes: { ...draft.sizes, [key]: e.target.value } })}
            />
          </label>
        ))}
        <label>
          Shoe size system
          <select value={draft.shoe_system} onChange={(e) => change({ shoe_system: e.target.value })}>
            {["UK", "EU", "US"].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
      </div>
      <label className={styles.wide}>
        Likes (colours, cuts, brands)
        <input maxLength={300} value={draft.likes} onChange={(e) => change({ likes: e.target.value })} />
      </label>
      <label className={styles.wide}>
        Rather not wear
        <input maxLength={300} value={draft.dislikes} onChange={(e) => change({ dislikes: e.target.value })} />
      </label>
      <div className={styles.row}>
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Saving…" : "Save details"}
        </button>
        {note && (
          <span className={note.error ? "notice" : "muted"} role={note.error ? "alert" : "status"}>
            {note.text}
          </span>
        )}
      </div>
    </form>
  );
}
