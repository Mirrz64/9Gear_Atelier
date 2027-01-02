"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AccountBar } from "@/components/AccountBar";
import { AuthGate } from "@/components/AuthGate";
import { ProjectBar } from "@/components/ProjectBar";
import { useAccount } from "@/lib/account";
import { addToProject, ApiError, fileUrl } from "@/lib/api";
import { listFloorplans, uploadFloorplan, type FloorPlanSummary } from "@/lib/floorplans";
import styles from "./floorplans.module.css";

function Floorplans() {
  const router = useRouter();
  const me = useAccount();
  const [plans, setPlans] = useState<FloorPlanSummary[] | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [hint, setHint] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [projectId, setProjectId] = useState<string | null>(null);
  useEffect(() => setProjectId(new URLSearchParams(window.location.search).get("project")), []);

  const cost = (me?.costs as Record<string, number> | undefined)?.floorplan ?? 2;

  useEffect(() => {
    listFloorplans()
      .then((r) => setPlans(r.floorplans))
      .catch((err: unknown) => {
        setPlans([]);
        setError(err instanceof ApiError ? err.message : "Your floor plans could not be loaded.");
      });
  }, []);

  async function read() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const plan = await uploadFloorplan(file, name, hint);
      // If adding fails, still open the plan (the credits are spent); it can be added from the project page later.
      if (projectId) await addToProject(projectId, { plan_id: plan.id }).catch(() => undefined);
      router.push(`/floorplans/${plan.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The plan could not be read. Please try again.");
      setBusy(false);
    }
  }

  return (
    <div className="shell">
      <header className="masthead">
        <Link href="/design" className="wordmark">
          9Gear Atelier
        </Link>
        <AccountBar current="floorplans" />
      </header>

      <ProjectBar projectId={projectId} />
      <h1 className="page-title">Floor plans</h1>

      <section className={styles.upload} aria-labelledby="new-plan">
        <h2 id="new-plan" className={styles.sectionTitle}>
          Turn a floor plan into 3D
        </h2>
        <p className="muted">
          Upload a plan from a listing or a client. Atelier reads the rooms and sizes, you check them, then you can
          explore the property in 3D.
        </p>
        <div className={styles.uploadRow}>
          <label className="field">
            <span className="field__label">Floor plan image</span>
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              disabled={busy}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </label>
          <label className="field camera-only">
            <span className="field__label">Or photograph a plan or sketch</span>
            <input type="file" accept="image/*" capture="environment" disabled={busy} onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <label className="field">
            <span className="field__label">Name (optional)</span>
            <input
              className="field__input"
              placeholder="e.g. 12 Oak Road"
              value={name}
              maxLength={80}
              disabled={busy}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
        </div>
        <label className="field">
          <span className="field__label">A size you know (optional, helps with hand sketches)</span>
          <input
            className="field__input"
            placeholder="e.g. the lounge is 5 m wide, or the whole house is 9 m across"
            value={hint}
            maxLength={200}
            disabled={busy}
            onChange={(e) => setHint(e.target.value)}
          />
        </label>
        <button type="button" className="primary" disabled={!file || busy} onClick={read}>
          {busy ? "Reading the plan…" : `Read floor plan (${cost} credit${cost === 1 ? "" : "s"})`}
        </button>
        {busy && <p className="muted" role="status">This usually takes under a minute.</p>}
        {error && (
          <p className="field__help is-error" role="alert">
            {error}
          </p>
        )}
      </section>

      {plans && plans.length > 0 && (
        <section aria-labelledby="your-plans">
          <h2 id="your-plans" className={styles.sectionTitle}>
            Your floor plans
          </h2>
          <ul className="projects">
            {plans.map((p) => (
              <li key={p.id}>
                <Link href={`/floorplans/${p.id}`} className="project">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={fileUrl(p.image_url)} alt="" loading="lazy" className={styles.thumb} />
                  <span className="project__name">{p.name}</span>
                  <span className="project__meta">
                    {p.room_count} rooms, {p.confirmed ? "checked" : "needs checking"}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

export default function FloorplansPage() {
  return (
    <AuthGate>
      <Floorplans />
    </AuthGate>
  );
}
