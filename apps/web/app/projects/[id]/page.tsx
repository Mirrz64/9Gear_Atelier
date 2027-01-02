"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AccountBar } from "@/components/AccountBar";
import { AuthGate } from "@/components/AuthGate";
import {
  ApiError, fileUrl, getProject, listStudios, studioName, updateProject, type ProjectDetail, type Studio,
} from "@/lib/api";

function ProjectPageBody({ id }: { id: string }) {
  const router = useRouter();
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [studios, setStudios] = useState<Studio[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getProject(id), listStudios()])
      .then(([p, s]) => {
        setProject(p);
        setStudios(s.studios);
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "This project could not be opened."));
  }, [id]);

  async function change(patch: { studio_id?: string; status?: string }) {
    setError(null);
    try {
      setProject(await updateProject(id, patch));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The project could not be updated.");
    }
  }

  return (
    <div className="shell">
      <header className="masthead">
        <Link href="/design" className="wordmark">
          9Gear Atelier
        </Link>
        <AccountBar current="projects" />
      </header>
      <p>
        <Link href="/projects" className="inline-link">All projects</Link>
      </p>
      {error && <p className="notice" role="alert">{error}</p>}
      {!project ? (
        !error && <p className="muted">Opening the project…</p>
      ) : (
        <>
          <h1 className="page-title">{project.name}</h1>
          <div className="project-bar">
            <label>
              Studio{" "}
              <select
                className="field__input project-bar__select"
                value={project.studio.id}
                onChange={(e) => change({ studio_id: e.target.value })}
              >
                {studios.map((s) => (
                  <option key={s.id} value={s.id}>
                    {studioName(s)}
                  </option>
                ))}
              </select>
            </label>
            <span className="muted">Sets the logo and details on quotes. Rebuild an existing quote to use its prices.</span>
          </div>

          <div className="project-bar">
            <Link href={`/floorplans?project=${id}`} className="primary">Start from a floor plan</Link>
            <Link href={`/design?project=${id}`} className="secondary">Design from a photo</Link>
            <button type="button" className="text-button" onClick={() => router.push("/projects")}>
              Save and continue later
            </button>
            <button type="button" className="text-button" onClick={() => change({ status: project.status === "finished" ? "open" : "finished" })}>
              {project.status === "finished" ? "Reopen project" : "Finish project"}
            </button>
            {project.status === "finished" && <strong>Finished</strong>}
          </div>

          {project.plans.length > 0 && (
            <>
              <h2 className="group__title">Floor plans</h2>
              <ul className="projects">
                {project.plans.map((p) => (
                  <li key={p.id}>
                    <Link href={`/floorplans/${p.id}`} className="project">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={fileUrl(p.image_url)} alt="" loading="lazy" />
                      <span className="project__name">{p.name}</span>
                      <span className="project__meta">{p.room_count} rooms</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </>
          )}

          {project.designs.length > 0 && (
            <>
              <h2 className="group__title">Designs</h2>
              <ul className="projects">
                {project.designs.map((d) => (
                  <li key={d.id}>
                    <Link href={`/design?design=${d.id}`} className="project">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={fileUrl(d.image_url)} alt="" loading="lazy" />
                      <span className="project__name">{d.room || "Event design"}</span>
                      <span className="project__meta">{d.style.replace(/_/g, " ")}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </div>
  );
}

export default function ProjectPage() {
  const params = useParams();
  const id = typeof params?.id === "string" ? params.id : null;
  return <AuthGate>{id ? <ProjectPageBody id={id} /> : null}</AuthGate>;
}
