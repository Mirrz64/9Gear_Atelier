"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, getProject, projectContaining, updateProject, type Project } from "@/lib/api";

type Props = {
  /** The design or floor plan on screen. */
  design?: string;
  plan?: string;
  /** Opened from a project page, before there is anything to look up. */
  projectId?: string | null;
  /** There are changes that leaving would lose. */
  dirty?: boolean;
};

/** Says which project and studio the work belongs to, and how to leave it or finish it. */
export function ProjectBar({ design, plan, projectId, dirty = false }: Props) {
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      const found = design || plan ? (await projectContaining({ design, plan })).project : null;
      return found ?? (projectId ? await getProject(projectId) : null);
    };
    load()
      .then((p) => !cancelled && setProject(p))
      .catch(() => !cancelled && setProject(null));
    return () => {
      cancelled = true;
    };
  }, [design, plan, projectId]);

  if (!project) return null;

  async function setStatus(status: "open" | "finished") {
    if (!project) return;
    setError(null);
    try {
      setProject(await updateProject(project.id, { status }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The project could not be updated.");
    }
  }

  return (
    <div className="project-bar">
      <span>
        Project <strong>{project.name}</strong> · {project.studio.name}
        {project.status === "finished" ? " · Finished" : ""}
      </span>
      <Link
        href={`/projects/${project.id}`}
        className="text-button"
        onClick={(e) => {
          if (dirty && !window.confirm("Your layout changes aren't saved. Leave without saving?")) e.preventDefault();
        }}
      >
        Back to project (continue later)
      </Link>
      <button type="button" className="text-button" disabled={dirty} onClick={() => setStatus(project.status === "finished" ? "open" : "finished")}>
        {project.status === "finished" ? "Reopen project" : "Finish project"}
      </button>
      {error && <span role="alert">{error}</span>}
    </div>
  );
}
