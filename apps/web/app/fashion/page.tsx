"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { PrivatePhoto } from "@/components/fashion/PrivatePhoto";
import { createProfile, label, listProfiles, message, type Profile } from "@/lib/fashion";
import styles from "./fashion.module.css";

export default function Profiles() {
  const router = useRouter();
  const [profiles, setProfiles] = useState<Profile[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [range, setRange] = useState("both");
  const [adult, setAdult] = useState(false);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    listProfiles()
      .then((r) => setProfiles(r.profiles))
      .catch((e) => setError(message(e)));
  }, []);

  const kind = profiles?.some((p) => p.kind === "self") ? "client" : "self";

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const made = await createProfile({ kind, name, range, adult, consent });
      router.push(`/fashion/profiles/${made.id}`);
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }

  return (
    <>
      <h1 className={styles.title}>Profiles</h1>
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
      {profiles === null && !error && <p className="muted">Loading…</p>}

      {profiles && profiles.length > 0 && (
        <ul className={styles.grid}>
          {profiles.map((p) => (
            <li key={p.id} style={{ display: "grid", gap: 8 }}>
              <Link href={`/fashion/profiles/${p.id}`} className={styles.tile}>
                <PrivatePhoto
                  path={`/profiles/${p.id}/photo`}
                  version={p.photo_version}
                  alt={p.photo_version ? `Photo of ${p.name}` : `No photo of ${p.name} yet`}
                  className={styles.photo}
                />
                <strong>{p.name}</strong>
                <span className="muted">
                  {p.kind === "self" ? "You" : "Client"} · {p.item_count} piece{p.item_count === 1 ? "" : "s"}
                </span>
              </Link>
              <Link href={`/fashion/profiles/${p.id}/style`} className="secondary" style={{ textAlign: "center", textDecoration: "none" }}>
                Style {p.kind === "self" ? "me" : p.name}
              </Link>
            </li>
          ))}
        </ul>
      )}

      {profiles && (
        <form className={styles.card} onSubmit={create}>
          <h2 className={styles.heading}>{kind === "self" ? "Start with your own profile" : "Add a client"}</h2>
          <div className={styles.fields}>
            <label>
              Name
              <input required maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <label>
              Clothes to suggest
              <select value={range} onChange={(e) => setRange(e.target.value)}>
                {["womenswear", "menswear", "both"].map((r) => (
                  <option key={r} value={r}>
                    {label(r)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className={styles.check}>
            <input type="checkbox" checked={adult} onChange={(e) => setAdult(e.target.checked)} />
            {kind === "self" ? "I am 18 or over." : "My client is 18 or over."}
          </label>
          <label className={styles.check}>
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            {kind === "self"
              ? "I agree to Atelier storing my photos and measurements. I can delete them at any time."
              : "My client has agreed to Atelier storing their photos and measurements. I can delete them at any time."}
          </label>
          <div>
            <button type="submit" className="primary" disabled={busy || !name.trim() || !adult || !consent}>
              {busy ? "Saving…" : "Create profile"}
            </button>
          </div>
        </form>
      )}
    </>
  );
}
