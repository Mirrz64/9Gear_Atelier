"use client";

import { useState } from "react";
import { ApiError, downloadImage, fileUrl, makeReel } from "@/lib/api";

type Props = {
  designId: string;
  fileStem: string;
  disabled?: boolean;
};

export function ReelPanel({ designId, fileStem, disabled }: Props) {
  const [url, setUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function make(refresh = false) {
    setLoading(true);
    setError(null);
    try {
      const result = await makeReel(designId, refresh);
      setUrl(`${result.video_url}?v=${Date.now()}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The reel could not be made. Try again.");
    } finally {
      setLoading(false);
    }
  }

  async function download() {
    if (!url) return;
    try {
      await downloadImage(fileUrl(url.split("?")[0]), `${fileStem}-reveal.mp4`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The reel could not be downloaded.");
    }
  }

  return (
    <section className="walk" aria-labelledby="reel-title" aria-busy={loading}>
      <h2 id="reel-title" className="decor__title">
        Reveal reel
      </h2>
      {url ? (
        <>
          <video className="reel__video" src={fileUrl(url)} controls playsInline autoPlay muted loop />
          <div className="decor__buttons">
            <button type="button" className="chip" onClick={download}>
              Download reel
            </button>
            <button type="button" className="chip" disabled={disabled || loading} onClick={() => make(true)}>
              {loading ? "Making…" : "Make it again"}
            </button>
          </div>
        </>
      ) : (
        <div className="decor__start">
          <p className="decor__intro">
            A vertical before-and-after video, ready for Instagram, TikTok or WhatsApp status. Free to make.
          </p>
          <button type="button" className="decor__action" disabled={disabled || loading} onClick={() => make()}>
            {loading ? "Making your reel…" : "Make reveal reel"}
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
