"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { ApiError, createProject, fileUrl, listProjects, listStudios, studioName, type Project, type Studio } from "@/lib/api";

const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

export function ProjectList() {
  const router = useRouter();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [studios, setStudios] = useState<Studio[]>([]);
  const [name, setName] = useState("");
  const [studioId, setStudioId] = useState("default");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([listProjects(), listStudios()])
      .then(([p, s]) => {
        setProjects(p.projects);
        setStudios(s.studios);
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "Your projects could not be loaded."));
  }, []);

  async function create(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const made = await createProject(name, studioId);
      router.push(`/projects/${made.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The project could not be created.");
      setBusy(false);
    }
  }

  return (
    <section>
      <form className="project-bar" onSubmit={create}>
        <input
          className="field__input project-bar__select"
          placeholder="New project name"
          aria-label="New project name"
          value={name}
          maxLength={80}
          onChange={(e) => setName(e.target.value)}
        />
        <label>
          Studio{" "}
          <select className="field__input project-bar__select" value={studioId} onChange={(e) => setStudioId(e.target.value)}>
            {studios.map((s) => (
              <option key={s.id} value={s.id}>
                {studioName(s)}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="primary" disabled={busy || !name.trim()}>
          {busy ? "Creating…" : "Create project"}
        </button>
        <Link href="/studio" className="text-button">
          Manage studios
        </Link>
      </form>
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
      {projects && projects.length > 0 && (
        <ul className="projects">
          {projects.map((p) => (
            <li key={p.id}>
              <Link href={`/projects/${p.id}`} className="project">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                {p.cover_url && <img src={fileUrl(p.cover_url)} alt="" loading="lazy" />}
                <span className="project__name">{p.name}</span>
                <span className="project__meta">
                  {p.studio.name} · {p.status === "finished" ? "Finished" : "In progress"}
                </span>
                <span className="project__meta">
                  {count(p.plan_count, "floor plan")}, {count(p.design_count, "design")}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
