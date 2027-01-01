"use client";

import { useState } from "react";
import { ApiError, downloadMoodboard } from "@/lib/api";

/** Copyable links a designer can send to a client. Neither link needs the client to sign in. */
export function ShareLinks({ designId }: { designId: string }) {
  const [copied, setCopied] = useState<string | null>(null);
  const [board, setBoard] = useState<{ busy: boolean; error?: string }>({ busy: false });
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const links = [
    { key: "reveal", label: "Before and after", hint: "A quick look with a slider and the reel", href: `${origin}/reveal/${designId}` },
    { key: "proposal", label: "Full proposal", hint: "Prices, items, comments and approval", href: `${origin}/proposal/${designId}` },
  ];

  async function copy(key: string, href: string) {
    try {
      await navigator.clipboard.writeText(href);
      setCopied(key);
      setTimeout(() => setCopied((c) => (c === key ? null : c)), 2000);
    } catch {
      window.prompt("Copy this link:", href);
    }
  }

  async function moodboard() {
    setBoard({ busy: true });
    try {
      await downloadMoodboard(designId);
      setBoard({ busy: false });
    } catch (err) {
      setBoard({ busy: false, error: err instanceof ApiError ? err.message : "The mood board could not be made." });
    }
  }

  return (
    <section className="decor" aria-label="Share with a client">
      <h3 className="group__title">Share with a client</h3>
      <p className="muted">Anyone with a link can open it, so send it only to the people you mean to.</p>
      <ul className="share-links">
        {links.map((l) => (
          <li key={l.key}>
            <span>
              <strong>{l.label}</strong> <span className="muted">{l.hint}</span>
            </span>
            <button type="button" className="secondary" onClick={() => copy(l.key, l.href)}>
              {copied === l.key ? "Copied" : "Copy link"}
            </button>
            <a href={l.href} target="_blank" rel="noreferrer" className="text-button">
              Open
            </a>
          </li>
        ))}
      </ul>
      <p>
        <button type="button" className="secondary" disabled={board.busy} onClick={moodboard}>
          {board.busy ? "Making the board…" : "Download mood board (PDF)"}
        </button>{" "}
        <span className="muted">One page with the design, its colours and key pieces. Free.</span>
      </p>
      {board.error && <p className="field__help is-error" role="alert">{board.error}</p>}
    </section>
  );
}
