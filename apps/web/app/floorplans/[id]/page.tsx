"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AccountBar } from "@/components/AccountBar";
import { AuthGate } from "@/components/AuthGate";
import { FloorplanEditor } from "@/components/FloorplanEditor";
import { FurnishPanel } from "@/components/FurnishPanel";
import { ProjectBar } from "@/components/ProjectBar";
import { RoomsPanel } from "@/components/RoomsPanel";
import { FloorplanViewer } from "@/components/FloorplanViewer";
import { ApiError, fileUrl } from "@/lib/api";
import { deleteFloorplan, getFloorplan, saveFloorplan, type FloorPlan, type Layout } from "@/lib/floorplans";
import styles from "../floorplans.module.css";

function Plan({ id }: { id: string }) {
  const router = useRouter();
  const [plan, setPlan] = useState<FloorPlan | null>(null);
  const [layout, setLayout] = useState<Layout | null>(null);
  const [tab, setTab] = useState<"check" | "3d" | "furnish" | "rooms">("check");
  const [selected, setSelected] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; error?: boolean } | null>(null);

  useEffect(() => {
    getFloorplan(id)
      .then((p) => {
        setPlan(p);
        setLayout(p.layout);
        if (p.confirmed) setTab("3d");
      })
      .catch((err: unknown) =>
        setMessage({ text: err instanceof ApiError ? err.message : "This floor plan could not be opened.", error: true }),
      );
  }, [id]);

  // Warn before leaving with unsaved changes.
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  function edit(next: Layout) {
    setLayout(next);
    setDirty(true);
    setMessage(null);
  }

  async function confirm() {
    if (!layout) return;
    setBusy(true);
    setMessage(null);
    try {
      const saved = await saveFloorplan(id, layout);
      setPlan(saved);
      setLayout(saved.layout);
      setDirty(false);
      if (tab === "check") setTab("3d");
      setMessage({ text: "Layout confirmed." });
    } catch (err) {
      setMessage({ text: err instanceof ApiError ? err.message : "The layout could not be saved.", error: true });
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm("Delete this floor plan? This can't be undone.")) return;
    try {
      await deleteFloorplan(id);
      setDirty(false);
      router.push("/floorplans");
    } catch (err) {
      setMessage({ text: err instanceof ApiError ? err.message : "The floor plan could not be deleted.", error: true });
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

      <ProjectBar plan={id} dirty={dirty} />
      <p className={styles.back}>
        <Link href="/floorplans">All floor plans</Link>
      </p>

      {!plan || !layout ? (
        message ? (
          <p className="field__help is-error" role="alert">
            {message.text}
          </p>
        ) : (
          <p className="muted">Opening the floor plan…</p>
        )
      ) : (
        <>
          <div className={styles.titleRow}>
            <h1 className="page-title">{plan.name}</h1>
            <span className={plan.confirmed && !dirty ? styles.badgeOk : styles.badge}>
              {dirty ? "Unsaved changes" : plan.confirmed ? "Checked" : "Needs checking"}
            </span>
          </div>

          <div className={styles.seg} role="tablist" aria-label="Floor plan">
            <button type="button" role="tab" aria-selected={tab === "check"} aria-pressed={tab === "check"} onClick={() => setTab("check")}>
              Check layout
            </button>
            <button type="button" role="tab" aria-selected={tab === "3d"} aria-pressed={tab === "3d"} onClick={() => setTab("3d")}>
              3D view
            </button>
            <button type="button" role="tab" aria-selected={tab === "furnish"} aria-pressed={tab === "furnish"} onClick={() => setTab("furnish")}>
              Furnish
            </button>
            <button type="button" role="tab" aria-selected={tab === "rooms"} aria-pressed={tab === "rooms"} onClick={() => setTab("rooms")}>
              Rooms
            </button>
          </div>

          {tab === "check" ? (
            <div className={styles.checkGrid}>
              <figure className={styles.original}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={fileUrl(plan.image_url)} alt={`Original floor plan for ${plan.name}`} />
                <figcaption className="muted">The plan you uploaded, to compare against.</figcaption>
              </figure>
              <div>
                <p className="muted">
                  Check each room against the plan. Sizes are in metres, measured from the top-left corner of each
                  floor. The 3D view updates as you edit.
                </p>
                <FloorplanEditor layout={layout} onChange={edit} selectedId={selected} onSelect={setSelected} planImage={fileUrl(plan.image_url)} />
              </div>
            </div>
          ) : tab === "3d" ? (
            <FloorplanViewer layout={layout} selectedId={selected} onSelect={setSelected} />
          ) : tab === "rooms" ? (
            <RoomsPanel
              plan={plan}
              dirty={dirty}
              onPlan={(p) => {
                setPlan(p);
                if (!dirty) setLayout(p.layout);
              }}
              onPlaced={(roomId) => {
                setSelected(roomId);
                setMessage({
                  text: "The plan now follows this design. Open Furnish to move pieces or make the top-down picture from it.",
                });
              }}
            />
          ) : (
            <FurnishPanel
              plan={plan}
              layout={layout}
              dirty={dirty}
              selectedId={selected}
              onSelect={setSelected}
              onPlan={(p) => {
                setPlan(p);
                setLayout(p.layout);
              }}
              onEdit={edit}
            />
          )}

          <div className={styles.actions}>
            <button type="button" className="primary" disabled={busy || (plan.confirmed && !dirty)} onClick={confirm}>
              {busy ? "Saving…" : plan.confirmed && !dirty ? "Layout confirmed" : "Confirm layout"}
            </button>
            <button type="button" className="text-button" onClick={remove}>
              Delete floor plan
            </button>
          </div>
          {message && (
            <p className={message.error ? "field__help is-error" : "muted"} role={message.error ? "alert" : "status"}>
              {message.text}
            </p>
          )}
        </>
      )}
    </div>
  );
}

export default function FloorplanPage() {
  const params = useParams();
  const id = typeof params?.id === "string" ? params.id : null;
  return <AuthGate>{id ? <Plan id={id} /> : null}</AuthGate>;
}
