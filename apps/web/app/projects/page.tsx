"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AccountBar } from "@/components/AccountBar";
import { AuthGate } from "@/components/AuthGate";
import { ProjectList } from "@/components/ProjectList";
import { ApiError, fileUrl, getMyDesigns, getStyles, type StyleLibrary } from "@/lib/api";

type Row = Awaited<ReturnType<typeof getMyDesigns>>["designs"][number];

function Projects() {
  const [designs, setDesigns] = useState<Row[] | null>(null);
  const [library, setLibrary] = useState<StyleLibrary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getMyDesigns()
      .then((r) => setDesigns(r.designs))
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "Your projects could not be loaded."));
    getStyles().then(setLibrary).catch(() => setLibrary(null));
  }, []);

  const name = (d: Row) => {
    const styleName = library?.[d.mode ?? "interior"]?.find((s) => s.key === d.style)?.name ?? d.style ?? "Design";
    return d.mode === "interior" && d.room ? `${styleName} ${d.room}` : styleName;
  };

  return (
    <div className="shell">
      <header className="masthead">
        <Link href="/design" className="wordmark">
          9Gear Atelier
        </Link>
        <AccountBar current="projects" />
      </header>
      <h1 className="page-title">Your projects</h1>
      <ProjectList />
      <h2 className="group__title">All designs</h2>
      {error && <p className="notice">{error}</p>}
      {designs === null && !error && <p className="muted">Loading…</p>}
      {designs?.length === 0 && (
        <p className="muted">
          Nothing here yet. <Link href="/design">Design your first room or venue</Link>.
        </p>
      )}
      {designs && designs.length > 0 && (
        <ul className="projects">
          {designs.map((d) => (
            <li key={d.id}>
              <Link href={`/design?design=${d.id}`} className="project">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={fileUrl(d.image_url)} alt="" loading="lazy" />
                <span className="project__name">{name(d)}</span>
                <span className="project__meta">
                  {d.kind === "refine" && d.instruction ? `Changed: ${d.instruction}` : d.palette}
                </span>
                {d.client && (d.client.approved || d.client.comments > 0) && (
                  <span className="project__meta">
                    {d.client.approved ? "Approved by client" : ""}
                    {d.client.approved && d.client.unread > 0 ? " · " : ""}
                    {d.client.unread > 0 ? `${d.client.unread} new comment${d.client.unread === 1 ? "" : "s"}` : ""}
                    {!d.client.approved && d.client.unread === 0 ? `${d.client.comments} comment${d.client.comments === 1 ? "" : "s"}` : ""}
                  </span>
                )}
                <span className="project__meta">
                  {new Date(d.created_at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function ProjectsPage() {
  return (
    <AuthGate>
      <Projects />
    </AuthGate>
  );
}
