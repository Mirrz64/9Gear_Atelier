"use client";

import { useRef, useState } from "react";
import { MAX_UPLOAD_MB } from "@/lib/api";

const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

type Props = {
  file: File | null;
  previewUrl: string | null;
  disabled?: boolean;
  onFile: (file: File) => void;
  onReject: (message: string) => void;
};

export function PhotoDrop({ file, previewUrl, disabled, onFile, onReject }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const cameraRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  function accept(candidate: File | undefined) {
    if (!candidate) return;
    if (!ACCEPTED.includes(candidate.type)) {
      onReject("Use a JPEG, PNG or WebP photo.");
      return;
    }
    if (candidate.size > MAX_UPLOAD_MB * 1024 * 1024) {
      onReject(`That photo is over ${MAX_UPLOAD_MB} MB. Choose a smaller one.`);
      return;
    }
    onFile(candidate);
  }

  return (
    <div
      className={`drop${dragging ? " drop--active" : ""}${file ? " drop--filled" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled) setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        if (!disabled) accept(e.dataTransfer.files[0]);
      }}
    >
      <input
        ref={inputRef}
        id="photo"
        type="file"
        accept={ACCEPTED.join(",")}
        className="visually-hidden"
        disabled={disabled}
        onChange={(e) => {
          accept(e.target.files?.[0]);
          e.target.value = ""; // allow choosing the same file again
        }}
      />
      <input
        ref={cameraRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="visually-hidden"
        tabIndex={-1}
        disabled={disabled}
        onChange={(e) => {
          accept(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
      {file && previewUrl ? (
        <div className="drop__chosen">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={previewUrl} alt="" className="drop__thumb" />
          <div className="drop__meta">
            <span className="drop__name">{file.name}</span>
            <label htmlFor="photo" className="text-button">
              Change photo
            </label>
          </div>
        </div>
      ) : (
        <label htmlFor="photo" className="drop__empty">
          <span className="drop__title">Add a photo</span>
          <span className="drop__hint">Drop it here or tap to choose. JPEG, PNG or WebP, up to {MAX_UPLOAD_MB} MB.</span>
        </label>
      )}
      <button type="button" className="secondary camera-only" disabled={disabled} onClick={() => cameraRef.current?.click()}>
        Take a photo
      </button>
    </div>
  );
}
