"use client";

import { useEffect, useState } from "react";
import styles from "@/app/fashion/fashion.module.css";
import { PrivatePhoto } from "@/components/fashion/PrivatePhoto";
import { deleteLook, getLook, label, makeSpin, message, photoBlob, type Look, type Options } from "@/lib/fashion";
import { creditsChanged } from "@/lib/api";

const working = (look: Look) => look.pictures.status === "working" || look.spin.status === "working";

/** One suggested outfit: the person wearing it, each piece with brand and size, then the 360 view if wanted. */
export function LookBoard({ initial, options, onDeleted }: { initial: Look; options: Options; onDeleted: (id: string) => void }) {
  const [look, setLook] = useState(initial);
  const [seconds, setSeconds] = useState(options.spin.options.at(-1)?.seconds ?? 8);
  const [video, setVideo] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // check on pictures and video while they are being made
  useEffect(() => {
    if (!working(look)) return;
    const timer = setTimeout(() => {
      getLook(look.id)
        .then((next) => {
          setLook(next);
          if (!working(next)) creditsChanged(); // a failure gives credits back
        })
        .catch(() => setLook({ ...look }));
    }, 4000);
    return () => clearTimeout(timer);
  }, [look]);

  useEffect(() => {
    if (look.spin.status !== "done") return;
    let live = true;
    let url: string | null = null;
    photoBlob(`/looks/${look.id}/media/spin.mp4`)
      .then((blob) => {
        if (!live) return;
        url = URL.createObjectURL(blob);
        setVideo(url);
      })
      .catch((e) => setError(message(e)));
    return () => {
      live = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [look.id, look.spin.status]);

  async function approve() {
    setBusy(true);
    setError(null);
    try {
      setLook(await makeSpin(look.id, seconds));
      creditsChanged();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm(`Delete the look "${look.title}"?`)) return;
    try {
      await deleteLook(look.id);
      onDeleted(look.id);
    } catch (err) {
      setError(message(err));
    }
  }

  const drawn = look.pictures.status === "done";
  const version = drawn ? 1 : null;
  const cost = options.spin.options.find((o) => o.seconds === seconds)?.cost;

  return (
    <article className={styles.card}>
      <div className={styles.board}>
        <h2 className={styles.boardTitle}>{look.title}</h2>
        {look.pictures.status === "working" && (
          <p className="muted" role="status">
            Drawing your look. This can take a few minutes.
          </p>
        )}
        {look.pictures.status === "failed" && (
          <p className="notice" role="alert">
            The pictures could not be made, so your credits were returned. The pieces are still listed below.
          </p>
        )}
        <div className={styles.boardBody}>
          <PrivatePhoto path={`/looks/${look.id}/media/worn.jpg`} version={version} alt={`The look "${look.title}" being worn`} className={styles.worn} />
          <ul className={styles.pieces}>
            {look.pieces.map((p, n) => (
              <li key={n} className={styles.piece}>
                <PrivatePhoto path={`/looks/${look.id}/media/${n}.jpg`} version={version} alt={p.name} />
                <strong>{p.name}</strong>
                <span>{p.wardrobe_id ? "From your wardrobe" : p.brand && `Try ${p.brand}`}</span>
                {p.wardrobe_id && p.brand && <span>{p.brand}</span>}
                <span className="muted">
                  {label(p.category)} · size: {p.size}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {look.why && <p>{look.why}</p>}
      <p className="muted">
        Pictures are AI previews, not a fit guarantee. Brands are ideas to look for: check stock, price and size chart with the shop.
      </p>

      {look.spin.status === "done" &&
        (video ? <video src={video} className={styles.spin} controls autoPlay loop muted playsInline /> : <p className="muted">Loading the 360° view…</p>)}
      {look.spin.status === "done" && <p className="muted">The back view is the AI&apos;s best guess.</p>}
      {look.spin.status === "working" && (
        <p className="muted" role="status">
          Making your 360° view. This can take a few minutes.
        </p>
      )}
      {look.spin.status === "failed" && <p className="notice">The 360° view could not be made. Your credits were returned.</p>}
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}

      <div className={styles.row}>
        {drawn && (look.spin.status === "none" || look.spin.status === "failed") && (
          <>
            <button type="button" className="primary" disabled={busy} onClick={approve}>
              I like it: show it in 360°{cost ? ` (${cost} credits)` : ""}
            </button>
            <label>
              <span className="visually-hidden">Video length</span>
              <select value={seconds} onChange={(e) => setSeconds(Number(e.target.value))}>
                {options.spin.options.map((o) => (
                  <option key={o.seconds} value={o.seconds}>
                    {o.seconds} seconds
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
        <button type="button" className="text-button" onClick={remove}>
          Delete look
        </button>
      </div>
    </article>
  );
}
