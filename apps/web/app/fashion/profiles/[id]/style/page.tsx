"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { LookBoard } from "@/components/fashion/LookBoard";
import { creditsChanged } from "@/lib/api";
import {
  getOptions, getProfile, label, listLooks, message, suggestLooks, type Brief, type Look, type Options, type Profile,
} from "@/lib/fashion";
import styles from "../../../fashion.module.css";

const EMPTY: Brief = {
  occasion: "", when: "", place: "", weather: "", mood: [], style: [], colours: [], avoid_colours: [], budget: "", notes: "", source: "both",
};
const OCCASION_IDEAS = ["Work", "Job interview", "Wedding", "Owambe", "Date night", "Church", "Birthday party", "Travel", "Everyday"];
const FREE_TEXT = [
  ["when", "When", "Saturday evening"],
  ["place", "Where", "Garden venue in Lagos"],
  ["weather", "Weather", "Warm, may rain"],
  ["budget", "Budget", "Up to £150"],
] as const;

function Chips({ legend, choices, picked, onChange }: {
  legend: string;
  choices: string[];
  picked: string[];
  onChange: (next: string[]) => void;
}) {
  return (
    <fieldset className={styles.chips}>
      <legend>{legend}</legend>
      {choices.map((c) => {
        const on = picked.includes(c);
        return (
          <button key={c} type="button" className={styles.chip} aria-pressed={on} onClick={() => onChange(on ? picked.filter((x) => x !== c) : [...picked, c])}>
            {label(c)}
          </button>
        );
      })}
    </fieldset>
  );
}

export default function StylePage() {
  const { id } = useParams<{ id: string }>();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [options, setOptions] = useState<Options | null>(null);
  const [looks, setLooks] = useState<Look[]>([]);
  const [brief, setBrief] = useState<Brief>(EMPTY);
  const [count, setCount] = useState(1);
  const [agreed, setAgreed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getProfile(id), getOptions(), listLooks(id)])
      .then(([p, o, l]) => {
        setProfile(p);
        setOptions(o);
        setLooks(l.looks);
      })
      .catch((e) => setError(message(e)));
  }, [id]);

  const set = (next: Partial<Brief>) => setBrief({ ...brief, ...next });

  async function suggest(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const made = await suggestLooks(id, brief, count);
      setLooks((old) => [...made.looks, ...old]);
      creditsChanged();
      setTimeout(() => document.getElementById("looks")?.scrollIntoView({ behavior: "smooth" }), 100);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  const alert = error && (
    <p className="notice" role="alert">
      {error}
    </p>
  );
  if (!profile || !options) return alert || <p className="muted">Loading…</p>;

  return (
    <>
      <p>
        <Link href={`/fashion/profiles/${id}`} className="text-button">
          ← {profile.name}&apos;s profile and wardrobe
        </Link>
      </p>
      <h1 className={styles.title}>{profile.kind === "self" ? "What are you dressing for?" : `What is ${profile.name} dressing for?`}</h1>

      {!profile.photo_version && (
        <p className="notice">
          <Link href={`/fashion/profiles/${id}`}>Add a full-length photo</Link> first, so the look can be shown on{" "}
          {profile.kind === "self" ? "you" : "them"}.
        </p>
      )}

      <form className={styles.card} onSubmit={suggest}>
        <label className={styles.wide}>
          Occasion
          <input required maxLength={60} placeholder="Type it, or tap one below" value={brief.occasion} onChange={(e) => set({ occasion: e.target.value })} />
        </label>
        <div className={styles.row}>
          {OCCASION_IDEAS.map((o) => (
            <button key={o} type="button" className={styles.chip} aria-pressed={brief.occasion === o} onClick={() => set({ occasion: o })}>
              {o}
            </button>
          ))}
        </div>
        <Chips legend="Style" choices={options.styles} picked={brief.style} onChange={(style) => set({ style })} />
        <Chips legend="Colours I want" choices={options.colours} picked={brief.colours} onChange={(colours) => set({ colours })} />
        <Chips legend="Colours to avoid" choices={options.colours} picked={brief.avoid_colours} onChange={(avoid_colours) => set({ avoid_colours })} />
        <Chips legend="Mood" choices={options.moods} picked={brief.mood} onChange={(mood) => set({ mood })} />
        <div className={styles.fields}>
          {FREE_TEXT.map(([key, title, hint]) => (
            <label key={key}>
              {title}
              <input maxLength={key === "place" ? 80 : 60} placeholder={hint} value={brief[key]} onChange={(e) => set({ [key]: e.target.value })} />
            </label>
          ))}
          <label>
            Clothes from
            <select value={brief.source} onChange={(e) => set({ source: e.target.value as Brief["source"] })}>
              <option value="both">Wardrobe and new</option>
              <option value="wardrobe">Wardrobe only</option>
              <option value="new">New pieces only</option>
            </select>
          </label>
          <label>
            How many looks
            <select value={count} onChange={(e) => setCount(Number(e.target.value))}>
              {[1, 2, 3].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        </div>
        <label className={styles.wide}>
          Anything else?
          <input maxLength={300} placeholder="No heels. Something I can dance in." value={brief.notes} onChange={(e) => set({ notes: e.target.value })} />
        </label>
        <label className={styles.check}>
          <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
          {profile.kind === "self"
            ? "I agree to my photo being sent to an AI service to draw the look."
            : "My client agrees to their photo being sent to an AI service to draw the look."}
        </label>
        {alert}
        <div>
          <button type="submit" className="primary" disabled={busy || !agreed || !brief.occasion.trim() || !profile.photo_version}>
            {busy ? "Choosing the pieces…" : `Suggest ${count === 1 ? "a look" : `${count} looks`} (${count * options.look_cost} credits)`}
          </button>
        </div>
      </form>

      <div id="looks" />
      {looks.length > 0 && <h2 className={styles.heading}>Looks</h2>}
      {looks.map((look) => (
        <LookBoard key={look.id} initial={look} options={options} onDeleted={(gone) => setLooks((old) => old.filter((l) => l.id !== gone))} />
      ))}
    </>
  );
}
