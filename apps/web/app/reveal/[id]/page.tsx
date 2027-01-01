"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CompareSlider } from "@/components/CompareSlider";
import { ApiError, fileUrl, getProposal, type Proposal } from "@/lib/api";

/** A light public page for showing a client the before and after. No sign-in, no prices. */
export default function RevealPage() {
  const { id } = useParams<{ id: string }>();
  const [p, setP] = useState<Proposal | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getProposal(id)
      .then((data) => {
        setP(data);
        document.title = `${data.studio.business_name}: ${data.style_name}`;
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "This page could not be loaded."));
  }, [id]);

  if (!p) {
    return (
      <div className="shell">
        <p className={error ? "notice" : "muted"}>{error ?? "Loading…"}</p>
      </div>
    );
  }

  const { studio, design } = p;
  const title = design.mode === "interior" ? `${p.style_name} ${design.room}` : p.style_name;

  return (
    <div className="proposal-wrap reveal" style={{ "--brand": studio.brand_colour } as React.CSSProperties}>
      <article className="proposal">
        <header className="proposal__header">
          <h1>{title}</h1>
          <p className="muted">{studio.business_name}</p>
        </header>
        <CompareSlider before={fileUrl(p.before_url)} after={fileUrl(design.image_url)} afterAlt={`${title} design`} />
        {p.reel_url && (
          <video controls playsInline preload="metadata" src={fileUrl(p.reel_url)} style={{ width: "100%", maxWidth: 360, margin: "1rem auto", display: "block" }} />
        )}
        {p.walkthrough_url && (
          <video controls playsInline preload="metadata" src={fileUrl(p.walkthrough_url)} style={{ width: "100%", margin: "1rem 0" }} />
        )}
        <p>
          <Link href={`/proposal/${id}`} className="primary">
            See the full proposal and leave feedback
          </Link>
        </p>
        <footer className="proposal__footer">
          <p>
            <strong>{studio.business_name}</strong>
            {studio.email && <> &nbsp;|&nbsp; {studio.email}</>}
            {studio.phone && <> &nbsp;|&nbsp; {studio.phone}</>}
            {studio.website && <> &nbsp;|&nbsp; {studio.website}</>}
          </p>
          {studio.footer_note && <p className="muted">{studio.footer_note}</p>}
          <p className="proposal__credit">Visuals created with 9Gear Atelier.</p>
        </footer>
      </article>
    </div>
  );
}
