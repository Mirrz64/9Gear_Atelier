"use client";

import { useRef } from "react";
import { MAX_UPLOAD_MB } from "@/lib/api";

const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

/** Choose a photo from the device, or take one with the phone camera. */
export function PhotoPicker({ chooseLabel, disabled, onFile, onReject }: {
  chooseLabel: string;
  disabled?: boolean;
  onFile: (file: File) => void;
  onReject: (message: string) => void;
}) {
  const chooser = useRef<HTMLInputElement>(null);
  const camera = useRef<HTMLInputElement>(null);

  function take(input: HTMLInputElement) {
    const file = input.files?.[0];
    input.value = ""; // allow choosing the same file again
    if (!file) return;
    if (!ACCEPTED.includes(file.type)) return onReject("Use a JPEG, PNG or WebP photo.");
    if (file.size > MAX_UPLOAD_MB * 1024 * 1024) return onReject(`That photo is over ${MAX_UPLOAD_MB} MB.`);
    onFile(file);
  }

  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
      <input ref={chooser} type="file" accept={ACCEPTED.join(",")} hidden onChange={(e) => take(e.target)} />
      <input ref={camera} type="file" accept="image/*" capture="environment" hidden onChange={(e) => take(e.target)} />
      <button type="button" className="secondary" disabled={disabled} onClick={() => chooser.current?.click()}>
        {chooseLabel}
      </button>
      <button type="button" className="secondary camera-only" disabled={disabled} onClick={() => camera.current?.click()}>
        Take a photo
      </button>
    </div>
  );
}
