"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, downloadImage, fileUrl } from "@/lib/api";
import { getTour, startTour, type FloorPlan, type TourStatus } from "@/lib/floorplans";
import styles from "@/app/floorplans/floorplans.module.css";

const POLL_MS = 3000;

/** One video of the whole plan: each room's walkthrough, or its before/after where there is no walkthrough. */
export function TourPanel({ plan }: { plan: FloorPlan }) {
  const [tour, setTour] = useState<TourStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const working = tour?.status === "queued" || tour?.status === "running";
  // Designs added since the page loaded change what a tour would hold.
  const designCount = (plan.photos ?? []).reduce((n, p) => n + p.designs.length, 0);

  useEffect(() => {
    let live = true;
    getTour(plan.id)
      .then((t) => live && setTour(t))
      .catch(() => live && setTour(null));
    return () => {
      live = false;
    };
  }, [plan.id, designCount]);

  useEffect(() => {
    if (!working) return;
    timer.current = setTimeout(() => {
      getTour(plan.id)
        .then((next) => setTour((prev) => ({ ...next, sources: next.sources ?? prev?.sources ?? [] })))
        .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "Lost track of the tour. Reload to check."));
    }, POLL_MS);
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [plan.id, tour, working]);

  async function make(refresh = false) {
    setError(null);
    try {
      const next = await startTour(plan.id, refresh);
      setTour((prev) => ({ ...next, sources: next.sources ?? prev?.sources ?? [], max_rooms: next.max_rooms ?? prev?.max_rooms ?? 12 }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The tour could not be started.");
    }
  }

  async function download() {
    if (!tour?.video_url) return;
    try {
      await downloadImage(fileUrl(tour.video_url), `${plan.name || "plan"}-tour.mp4`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The video could not be downloaded.");
    }
  }

  // Nothing designed yet, or the server has no tour support: stay out of the way.
  if (!tour || !tour.sources || tour.sources.length === 0) return null;

  const walk = tour.sources.filter((s) => s.kind === "walkthrough").length;
  const reveal = tour.sources.length - walk;
  const enough = tour.sources.length >= 2;

  return (
    <section className={styles.roomCard} aria-label="Tour video" aria-busy={working}>
      <h3>
        Tour video <span className="muted">one video of the whole plan, free</span>
      </h3>

      {tour.status === "done" && tour.video_url && (
        <video key={tour.video_url} className="walk__video" src={fileUrl(tour.video_url)} controls playsInline preload="metadata" />
      )}

      <p className="muted">
        {enough
          ? `${tour.sources.length} rooms: ${walk} with a walkthrough${reveal ? `, ${reveal} shown as before and after` : ""}. The plan stays beside the video and lights up the room you are in.`
          : "Design at least two rooms and the tour can join them into one video."}
      </p>
      <ol className="muted">
        {tour.sources.map((s) => (
          <li key={s.room}>
            {s.name} · {s.kind === "walkthrough" ? "walkthrough" : "before and after"}
          </li>
        ))}
      </ol>
      {reveal > 0 && enough && (
        <p className="field__help">Make a walkthrough for a room (on its design) and it replaces the before and after in the next tour.</p>
      )}

      {working ? (
        <p role="status">Putting your tour together… this takes under a minute.</p>
      ) : (
        <div className="decor__buttons">
          {tour.status === "done" ? (
            <>
              <button type="button" className="chip" onClick={download}>
                Download tour
              </button>
              <button type="button" className="chip" onClick={() => make(true)}>
                Make it again with the latest designs
              </button>
            </>
          ) : (
            <button type="button" className="decor__action" disabled={!enough} onClick={() => make(tour.status === "failed")}>
              {tour.status === "failed" ? "Try again" : "Make tour video"}
            </button>
          )}
        </div>
      )}
      {tour.status === "failed" && tour.error && (
        <p className="notice" role="alert">
          {tour.error}
        </p>
      )}
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
