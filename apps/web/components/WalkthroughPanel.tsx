"use client";

import { useEffect, useRef, useState } from "react";
import {
  ApiError,
  downloadImage,
  fileUrl,
  getWalkthrough,
  startWalkthrough,
  type WalkthroughStatus,
} from "@/lib/api";

const POLL_MS = 5000;

type Props = {
  designId: string;
  fileStem: string;
  disabled?: boolean;
  cost?: number;
  lengths?: { seconds: number; cost: number }[];
  defaultSeconds?: number;
};

export function WalkthroughPanel({ designId, fileStem, disabled, cost: fullCost, lengths, defaultSeconds }: Props) {
  const [seconds, setSeconds] = useState<number | undefined>(defaultSeconds);
  useEffect(() => {
    setSeconds((current) => current ?? defaultSeconds);
  }, [defaultSeconds]);
  const cost = lengths?.find((l) => l.seconds === seconds)?.cost ?? fullCost;
  const [state, setState] = useState<WalkthroughStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [confirming, setConfirming] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const working = state?.status === "queued" || state?.status === "running";

  // Pick up a video (or a job in progress) that already exists for this design.
  useEffect(() => {
    getWalkthrough(designId)
      .then(setState)
      .catch(() => setState({ design_id: designId, status: "none" }));
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [designId]);

  // Poll while the video is being made.
  useEffect(() => {
    if (!working) return;
    timer.current = setTimeout(() => {
      getWalkthrough(designId)
        .then(setState)
        .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "Lost track of the video. Reload to check."));
    }, POLL_MS);
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [designId, state, working]);

  // Show elapsed time so a long wait feels alive.
  useEffect(() => {
    if (!working) return;
    setElapsed(0);
    const tick = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(tick);
  }, [working]);

  async function start(refresh = false) {
    setConfirming(false);
    setError(null);
    try {
      setState(await startWalkthrough(designId, refresh, seconds));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The walkthrough could not be started.");
    }
  }

  async function download() {
    if (!state?.video_url) return;
    try {
      await downloadImage(fileUrl(state.video_url), `${fileStem}-walkthrough.mp4`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The video could not be downloaded.");
    }
  }


  const lengthPicker = lengths && lengths.length > 1 && (
    <div className="walk__lengths" role="group" aria-label="Video length">
      {lengths.map((l) => (
        <button
          key={l.seconds}
          type="button"
          className="chip"
          aria-pressed={seconds === l.seconds}
          disabled={disabled}
          onClick={() => setSeconds(l.seconds)}
        >
          {l.seconds} seconds · {l.cost} credits
        </button>
      ))}
    </div>
  );

  const minutes = Math.floor(elapsed / 60);
  const clock = `${minutes}:${String(elapsed % 60).padStart(2, "0")}`;

  return (
    <section className="walk" aria-labelledby="walk-title" aria-busy={working}>
      <h2 id="walk-title" className="decor__title">
        Walkthrough
      </h2>

      {state?.status === "done" && state.video_url ? (
        <>
          <video
            key={state.video_url}
            className="walk__video"
            src={fileUrl(state.video_url)}
            controls
            playsInline
            loop
            preload="metadata"
          />
          {lengthPicker}
          <div className="decor__buttons">
            <button type="button" className="chip" onClick={download}>
              Download video
            </button>
            <button type="button" className="chip" disabled={disabled} onClick={() => start(true)}>
              Make another take{cost ? ` (${cost} credits${seconds ? `, ${seconds}s` : ""})` : ""}
            </button>
          </div>
          <p className="decor__note">
            The camera may reveal parts of the space that weren't in the photo. Those areas are imagined by the video model.
          </p>
        </>
      ) : working ? (
        <p className="walk__progress" role="status">
          Filming your walkthrough… {clock}
          <span className="decor__note">This usually takes 1 to 3 minutes. You can keep refining or listing items meanwhile.</span>
        </p>
      ) : confirming ? (
        <div className="walk__confirm">
          <p className="decor__intro">
            The video is made from this exact version, so finish any changes first. It takes 1 to 3 minutes
            {cost ? ` and uses ${cost} credits` : ""}. If it fails, the credits come back to you.
          </p>
          {lengthPicker}
          <div className="decor__buttons">
            <button type="button" className="decor__action" disabled={disabled} onClick={() => start()}>
              Yes, request walkthrough
            </button>
            <button type="button" className="chip" onClick={() => setConfirming(false)}>
              Not yet
            </button>
          </div>
        </div>
      ) : (
        <div className="decor__start">
          <p className="decor__intro">
            {state?.status === "failed"
              ? state.error ?? "The last attempt didn't work."
              : "Happy with this design? Request a short video that moves through the space, ready to send to a client."}
          </p>
          {lengthPicker}
          <button
            type="button"
            className="decor__action"
            disabled={disabled || !state}
            onClick={() => (state?.status === "failed" ? start() : setConfirming(true))}
          >
            {state?.status === "failed" ? "Try again" : "Request walkthrough video"}
          </button>
        </div>
      )}

      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
