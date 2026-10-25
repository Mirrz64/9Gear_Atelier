"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { CompareSlider } from "@/components/CompareSlider";
import { DecorListPanel } from "@/components/DecorListPanel";
import { ModeToggle } from "@/components/ModeToggle";
import { PhotoDrop } from "@/components/PhotoDrop";
import { RefineBox } from "@/components/RefineBox";
import { WalkthroughPanel } from "@/components/WalkthroughPanel";
import { StylePicker } from "@/components/StylePicker";
import {
  ApiError,
  createDesign,
  downloadImage,
  fileUrl,
  getStyles,
  refineDesign,
  type Design,
  type Mode,
  type StyleLibrary,
} from "@/lib/api";

const ROOM_PATTERN = /^[A-Za-z][A-Za-z \-']{0,39}$/;
const ROOM_SUGGESTIONS = ["bedroom", "living room", "kitchen", "dining room", "bathroom", "home office", "nursery"];

export default function Home() {
  const [library, setLibrary] = useState<StyleLibrary | null>(null);
  const [mode, setMode] = useState<Mode>("interior");
  const [styleKey, setStyleKey] = useState("");
  const [room, setRoom] = useState("living room");
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [busyMessage, setBusyMessage] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [design, setDesign] = useState<Design | null>(null);
  const [history, setHistory] = useState<Design[]>([]);
  const canvasRef = useRef<HTMLElement>(null);

  // Load the style library once.
  useEffect(() => {
    getStyles()
      .then((lib) => {
        setLibrary(lib);
        setStyleKey(lib.interior[0]?.key ?? "");
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "Styles could not be loaded."));
  }, []);

  // Free the local preview when the photo changes.
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  // Count seconds while a design is being generated.
  useEffect(() => {
    if (!generating) return;
    setElapsed(0);
    const timer = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [generating]);

  const styles = library?.[mode] ?? [];
  const chosenStyle = useMemo(() => styles.find((s) => s.key === styleKey), [styles, styleKey]);
  const roomValid = mode === "event" || ROOM_PATTERN.test(room.trim());
  const canGenerate = Boolean(file && chosenStyle && roomValid && !generating);
  const actionLabel = mode === "interior" ? "Design this room" : "Decorate this venue";

  function changeMode(next: Mode) {
    setMode(next);
    setStyleKey(library?.[next][0]?.key ?? "");
  }

  function changeFile(next: File) {
    setFile(next);
    setDesign(null);
    setHistory([]);
    setError(null);
  }

  async function generate() {
    if (!file || !chosenStyle) return;
    setBusyMessage(`Designing in ${chosenStyle.name}.`);
    setGenerating(true);
    setError(null);
    try {
      const result = await createDesign({ file, mode, style: chosenStyle.key, room: room.trim() });
      setDesign(result);
      setHistory((h) => [result, ...h]);
      canvasRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
    } finally {
      setGenerating(false);
    }
  }

  async function applyChange(instruction: string): Promise<boolean> {
    if (!design) return false;
    setBusyMessage("Applying your change.");
    setGenerating(true);
    setError(null);
    try {
      const result = await refineDesign(design.id, instruction);
      setDesign(result);
      setHistory((h) => [result, ...h]);
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The change could not be applied. Try again.");
      return false;
    } finally {
      setGenerating(false);
    }
  }

  async function download() {
    if (!design) return;
    try {
      await downloadImage(fileUrl(design.image_url), `9gear-atelier-${design.style}.png`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The image could not be downloaded.");
    }
  }

  const styleName = (key: string, m: Mode) => library?.[m].find((s) => s.key === key)?.name ?? key;
  const itemLabel = (item: Design) =>
    item.kind === "refine" && item.instruction ? item.instruction : styleName(item.style, item.mode);

  return (
    <div className="shell">
      <header className="masthead">
        <p className="wordmark">9Gear Atelier</p>
        <p className="masthead__line">Design any room or venue from a photo.</p>
      </header>

      <div className="workspace">
        <section className="controls" aria-label="Design settings">
          <div className="group">
            <h2 className="group__title">Your space</h2>
            <PhotoDrop
              file={file}
              previewUrl={previewUrl}
              disabled={generating}
              onFile={changeFile}
              onReject={setError}
            />
          </div>

          <div className="group">
            <h2 className="group__title">Project</h2>
            <ModeToggle value={mode} disabled={generating} onChange={changeMode} />
            {mode === "interior" && (
              <div className="field">
                <label htmlFor="room" className="field__label">
                  Room type
                </label>
                <input
                  id="room"
                  list="room-suggestions"
                  value={room}
                  disabled={generating}
                  onChange={(e) => setRoom(e.target.value)}
                  aria-invalid={!roomValid}
                  aria-describedby="room-help"
                  className="field__input"
                />
                <datalist id="room-suggestions">
                  {ROOM_SUGGESTIONS.map((r) => (
                    <option key={r} value={r} />
                  ))}
                </datalist>
                <p id="room-help" className={`field__help${roomValid ? "" : " is-error"}`}>
                  {roomValid ? "Keeps the room's purpose, so a bedroom stays a bedroom." : "Use letters only, for example living room."}
                </p>
              </div>
            )}
          </div>

          <div className="group">
            <h2 className="group__title">Style</h2>
            {library ? (
              <StylePicker styles={styles} value={styleKey} disabled={generating} onChange={setStyleKey} />
            ) : (
              <p className="muted">{error ? "Styles are unavailable." : "Loading styles…"}</p>
            )}
          </div>

          <div className="actions">
            {error && (
              <p className="notice" role="alert">
                {error}
              </p>
            )}
            <button type="button" className="primary" disabled={!canGenerate} onClick={generate}>
              {generating ? `Designing… ${elapsed}s` : actionLabel}
            </button>
            {!file && <p className="muted">Add a photo to start.</p>}
          </div>
        </section>

        <section className="canvas" ref={canvasRef} aria-label="Preview" aria-busy={generating}>
          {design ? (
            <>
              <div className="frame">
                <CompareSlider
                  key={design.id}
                  before={fileUrl(design.original_url)}
                  after={fileUrl(design.image_url)}
                  afterAlt={`${styleName(design.style, design.mode)} design`}
                />
                {generating && (
                  <div className="frame__working" role="status">
                    <p>{busyMessage}</p>
                    <p className="frame__sub">This usually takes 15 to 30 seconds.</p>
                  </div>
                )}
              </div>
              <div className="result-bar">
                <div>
                  <p className="result-bar__title">
                    {styleName(design.style, design.mode)}
                    {design.mode === "interior" ? ` ${design.room}` : " event"}
                  </p>
                  {design.kind === "refine" && design.instruction && (
                    <p className="result-bar__change">Changed: {design.instruction}</p>
                  )}
                </div>
                <button type="button" className="secondary" onClick={download} disabled={generating}>
                  Download image
                </button>
              </div>
              <RefineBox mode={design.mode} busy={generating} onApply={applyChange} />
              <WalkthroughPanel
                key={`walk-${design.id}`}
                designId={design.id}
                fileStem={`9gear-atelier-${design.style}`}
                disabled={generating}
              />
              <DecorListPanel
                key={design.id}
                designId={design.id}
                fileStem={`9gear-atelier-${design.style}`}
                disabled={generating}
              />
            </>
          ) : previewUrl ? (
            <div className="frame">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={previewUrl} alt="Your photo" />
              {generating && (
                <div className="frame__working" role="status">
                  <p>{busyMessage}</p>
                  <p className="frame__sub">This usually takes 15 to 30 seconds.</p>
                </div>
              )}
            </div>
          ) : (
            <div className="canvas__empty">
              <p className="canvas__empty-title">Your design appears here</p>
              <p>Shoot from a corner or doorway so most of the space is in the frame. Empty or cluttered rooms both work.</p>
            </div>
          )}

          {history.length > 1 && (
            <div className="history">
              <h2 className="group__title">Versions from this photo</h2>
              <ul className="history__list">
                {history.map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      className={`history__item${item.id === design?.id ? " is-current" : ""}`}
                      onClick={() => setDesign(item)}
                      disabled={generating}
                      aria-pressed={item.id === design?.id}
                    >
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={fileUrl(item.image_url)} alt="" />
                      <span>{itemLabel(item)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
