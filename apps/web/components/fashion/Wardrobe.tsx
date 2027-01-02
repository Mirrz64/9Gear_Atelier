"use client";

import { useEffect, useState } from "react";
import styles from "@/app/fashion/fashion.module.css";
import { PhotoPicker } from "@/components/fashion/PhotoPicker";
import { PrivatePhoto } from "@/components/fashion/PrivatePhoto";
import { addItem, deleteItem, label, message, updateItem, type Item, type ItemDetails, type Options } from "@/lib/fashion";

const EMPTY: ItemDetails = { name: "", category: "top", colour: "", brand: "", size: "", occasions: [], notes: "" };
const TEXT = ["colour", "brand", "size"] as const;

export function Wardrobe({ profileId, options, items, onChange }: {
  profileId: string;
  options: Options;
  items: Item[];
  onChange: (items: Item[]) => void;
}) {
  const [draft, setDraft] = useState<ItemDetails>(EMPTY);
  const [editing, setEditing] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [filter, setFilter] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!file) return setPreview(null);
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const reset = () => {
    setDraft(EMPTY);
    setEditing(null);
    setFile(null);
    setError(null);
  };

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!editing && !file) return setError("Add a photo of the piece first.");
    setBusy(true);
    setError(null);
    try {
      if (editing) {
        const saved = await updateItem(editing, draft);
        onChange(items.map((i) => (i.id === editing ? saved : i)));
      } else if (file) {
        onChange([await addItem(profileId, file, draft), ...items]);
      }
      reset();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(item: Item) {
    if (!window.confirm(`Remove "${item.name}" from the wardrobe? This can't be undone.`)) return;
    try {
      await deleteItem(item.id);
      onChange(items.filter((i) => i.id !== item.id));
      if (editing === item.id) reset();
    } catch (err) {
      setError(message(err));
    }
  }

  const used = options.categories.filter((c) => items.some((i) => i.category === c));
  const active = used.includes(filter) ? filter : "all";
  const shown = active === "all" ? items : items.filter((i) => i.category === active);

  return (
    <>
      <form id="piece" className={styles.card} onSubmit={save}>
        <h2 className={styles.heading}>{editing ? "Change this piece" : "Add a piece you own"}</h2>
        {!editing && (
          <>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            {preview && <img src={preview} alt="The piece you chose" className={styles.bodyPhoto} />}
            <PhotoPicker chooseLabel={file ? "Change photo" : "Choose a photo"} disabled={busy} onFile={setFile} onReject={setError} />
          </>
        )}
        <div className={styles.fields}>
          <label>
            Name
            <input required maxLength={80} placeholder="Navy blazer" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
          </label>
          <label>
            Category
            <select value={draft.category} onChange={(e) => setDraft({ ...draft, category: e.target.value })}>
              {options.categories.map((c) => (
                <option key={c} value={c}>
                  {label(c)}
                </option>
              ))}
            </select>
          </label>
          {TEXT.map((key) => (
            <label key={key}>
              {label(key)}
              <input maxLength={key === "size" ? 12 : 40} value={draft[key]} onChange={(e) => setDraft({ ...draft, [key]: e.target.value })} />
            </label>
          ))}
        </div>
        <fieldset className={styles.chips}>
          <legend>Good for</legend>
          {options.occasions.map((o) => {
            const on = draft.occasions.includes(o);
            return (
              <button
                key={o}
                type="button"
                className={styles.chip}
                aria-pressed={on}
                onClick={() => setDraft({ ...draft, occasions: on ? draft.occasions.filter((x) => x !== o) : [...draft.occasions, o] })}
              >
                {label(o)}
              </button>
            );
          })}
        </fieldset>
        <label className={styles.wide}>
          Notes
          <input maxLength={300} value={draft.notes} onChange={(e) => setDraft({ ...draft, notes: e.target.value })} />
        </label>
        {error && (
          <p className="notice" role="alert">
            {error}
          </p>
        )}
        <div className={styles.row}>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Saving…" : editing ? "Save changes" : "Add to wardrobe"}
          </button>
          {editing && (
            <button type="button" className="text-button" onClick={reset}>
              Cancel
            </button>
          )}
        </div>
      </form>

      <h2 className={styles.heading}>Wardrobe ({items.length})</h2>
      {items.length === 0 && <p className="muted">Nothing here yet.</p>}
      {used.length > 1 && (
        <div className={styles.row}>
          {["all", ...used].map((c) => (
            <button key={c} type="button" className={styles.chip} aria-pressed={active === c} onClick={() => setFilter(c)}>
              {label(c)}
            </button>
          ))}
        </div>
      )}
      <ul className={styles.grid}>
        {shown.map((item) => (
          <li key={item.id} className={styles.tile}>
            <PrivatePhoto path={`/items/${item.id}/photo`} version={item.photo_version} alt={item.name} className={styles.photo} />
            <strong>{item.name}</strong>
            <span className="muted">
              {[label(item.category), item.colour, item.brand, item.size && `size ${item.size}`].filter(Boolean).join(" · ")}
            </span>
            <span className={styles.row}>
              <button
                type="button"
                className="text-button"
                onClick={() => {
                  setEditing(item.id);
                  setFile(null);
                  setDraft({ ...EMPTY, ...item });
                  document.getElementById("piece")?.scrollIntoView({ behavior: "smooth" });
                }}
              >
                Edit
              </button>
              <button type="button" className="text-button" onClick={() => remove(item)}>
                Remove
              </button>
            </span>
          </li>
        ))}
      </ul>
    </>
  );
}
