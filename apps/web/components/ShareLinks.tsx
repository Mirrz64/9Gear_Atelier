"use client";

import { useState } from "react";

/** Copyable links a designer can send to a client. Neither link needs the client to sign in. */
export function ShareLinks({ designId }: { designId: string }) {
  const [copied, setCopied] = useState<string | null>(null);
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
    </section>
  );
}
