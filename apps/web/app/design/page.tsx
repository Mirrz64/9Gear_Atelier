"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { useAccount } from "@/lib/account";
import { AccountBar } from "@/components/AccountBar";
import { AuthGate } from "@/components/AuthGate";
import { ProjectBar } from "@/components/ProjectBar";
import { CompareSlider } from "@/components/CompareSlider";
import { DecorListPanel } from "@/components/DecorListPanel";
import { ModeToggle } from "@/components/ModeToggle";
import { PalettePicker } from "@/components/PalettePicker";
import { PhotoDrop } from "@/components/PhotoDrop";
import { ExtrasPicker } from "@/components/ExtrasPicker";
import { QuotePanel } from "@/components/QuotePanel";
import { ShareLinks } from "@/components/ShareLinks";
import { ReelPanel } from "@/components/ReelPanel";
import { RefineBox } from "@/components/RefineBox";
import { WalkthroughPanel } from "@/components/WalkthroughPanel";
import { StylePicker } from "@/components/StylePicker";
import {
  addToProject,
  ApiError,
  createDesign,
  downloadImage,
  fileUrl,
  getDesign,
  getExtras,
  getPalettes,
  getVersions,
  getStyles,
  MAX_VARIATIONS,
  refineDesign,
  type Design,
  type ExtraOption,
  type Mode,
  type Palette,
  type StyleLibrary,
} from "@/lib/api";

const ROOM_PATTERN = /^[A-Za-z][A-Za-z \-']{0,39}$/;
const ROOM_SUGGESTIONS = ["bedroom", "living room", "kitchen", "dining room", "bathroom", "home office", "nursery"];

export default function Home() {
  return (
    <AuthGate>
      <Designer />
    </AuthGate>
  );
}

function Designer() {
  const me = useAccount();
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
  const [projectId, setProjectId] = useState<string | null>(null);
  const [history, setHistory] = useState<Design[]>([]);
  const [compareId, setCompareId] = useState<string>("");
  const [palettes, setPalettes] = useState<Palette[]>([]);
  const [palette, setPalette] = useState("auto");
  const [extraOptions, setExtraOptions] = useState<Record<string, ExtraOption[]>>({});
  const [extras, setExtras] = useState<string[]>([]);
  const [customColours, setCustomColours] = useState<string[]>(["#1F2A44", "#C8A55A"]);
  const [variations, setVariations] = useState(2);
  const canvasRef = useRef<HTMLElement>(null);

  // Load the style library once.
  useEffect(() => {
    getStyles()
      .then((lib) => {
        setLibrary(lib);
        setStyleKey(lib.interior[0]?.key ?? "");
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "Styles could not be loaded."));
    getPalettes()
      .then(setPalettes)
      .catch(() => setPalettes([])); // Auto and custom colours still work without presets
    getExtras()
      .then(setExtraOptions)
      .catch(() => setExtraOptions({})); // add-ons are optional

    setProjectId(new URLSearchParams(window.location.search).get("project"));

    // Opened from the projects page: /?design=<id>
    const id = new URLSearchParams(window.location.search).get("design");
    if (id) {
      getDesign(id)
        .then((d) => {
          setMode(d.mode);
          setDesign(d);
          setHistory([d]);
          // earlier versions made from the same photo, so the history survives leaving and coming back
          getVersions(d.id)
            .then((r) => r.versions.length > 0 && setHistory(r.versions))
            .catch(() => undefined);
        })
        .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "That design could not be opened."));
    }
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
  const designCost = (me?.costs.design_option ?? 1) * variations;
  const actionLabel = `${mode === "interior" ? "Design this room" : "Decorate this venue"} (${
    variations > 1 ? `${variations} options, ` : ""
  }${designCost} credit${designCost === 1 ? "" : "s"})`;
  const options = design?.batch_id
    ? history
        .filter((h) => h.batch_id === design.batch_id && h.kind === "style")
        .sort((a, b) => (a.variant ?? 0) - (b.variant ?? 0))
    : [];

  function changeMode(next: Mode) {
    setMode(next);
    setExtras([]); // add-ons differ between interior and event designs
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
    setBusyMessage(
      variations > 1 ? `Designing ${variations} options in ${chosenStyle.name}.` : `Designing in ${chosenStyle.name}.`,
    );
    setGenerating(true);
    setError(null);
    try {
      const batch = await createDesign({
        file,
        mode,
        style: chosenStyle.key,
        room: room.trim(),
        variations,
        palette,
        colours: palette === "custom" ? customColours : [],
        extras,
      });
      setDesign(batch.designs[0]);
      setHistory((h) => [...batch.designs, ...h]);
      if (projectId) {
        try {
          for (const made of batch.designs) await addToProject(projectId, { design_id: made.id });
        } catch {
          setError("The design was made, but it couldn't be added to the project. It is under Projects.");
        }
      }
      if (batch.failed > 0) {
        setError(
          `${batch.failed} option${batch.failed > 1 ? "s" : ""} couldn't be made this time. Showing what worked.`,
        );
      }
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
    item.kind === "refine" && item.instruction
      ? item.instruction
      : `${styleName(item.style, item.mode)}${item.variant ? `, option ${item.variant}` : ""}`;

  return (
    <div className="shell">
      <header className="masthead">
        <p className="wordmark">9Gear Atelier</p>
        <p className="masthead__line">Design any room or venue from a photo.</p>
        <AccountBar current="design" />
      </header>

      <ProjectBar design={design?.id} projectId={projectId} />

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
            <p className="field__help">
              Have a floor plan?{" "}
              <Link href="/floorplans" className="inline-link">
                Start from your floor plan (preview)
              </Link>
            </p>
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
              <StylePicker
                key={mode}
                styles={styles}
                value={styleKey}
                disabled={generating}
                onChange={setStyleKey}
              />
            ) : (
              <p className="muted">{error ? "Styles are unavailable." : "Loading styles…"}</p>
            )}
          </div>

          <div className="group">
            <h2 className="group__title">Colours</h2>
            <PalettePicker
              palettes={palettes}
              value={palette}
              custom={customColours}
              disabled={generating}
              onChange={setPalette}
              onCustomChange={setCustomColours}
            />
          </div>

          {(extraOptions[mode]?.length ?? 0) > 0 && (
            <div className="group">
              <h2 className="group__title">Lighting and drapery</h2>
              <ExtrasPicker options={extraOptions[mode] ?? []} value={extras} disabled={generating} onChange={setExtras} />
            </div>
          )}

          <div className="group">
            <h2 className="group__title">Options</h2>
            <fieldset className="toggle toggle--three" disabled={generating}>
              <legend className="visually-hidden">Number of design options</legend>
              {Array.from({ length: MAX_VARIATIONS }, (_, i) => i + 1).map((n) => (
                <label key={n} className={`toggle__option${variations === n ? " is-on" : ""}`}>
                  <input
                    type="radio"
                    name="variations"
                    value={n}
                    checked={variations === n}
                    onChange={() => setVariations(n)}
                    className="visually-hidden"
                  />
                  {n}
                </label>
              ))}
            </fieldset>
            <p className="field__help">
              {variations === 1
                ? "One design per click."
                : `${variations} different takes on the same style, made at the same time. Each option is a separate image.`}
            </p>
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
              {options.length > 1 && design.kind === "style" && (
                <div className="option-tabs" role="group" aria-label="Design options">
                  {options.map((o) => (
                    <button
                      key={o.id}
                      type="button"
                      className={`option-tab${o.id === design.id ? " is-on" : ""}`}
                      aria-pressed={o.id === design.id}
                      disabled={generating}
                      onClick={() => setDesign(o)}
                    >
                      Option {o.variant}
                    </button>
                  ))}
                </div>
              )}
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
                  <p className="result-bar__change">{design.palette}</p>
                  {design.kind === "refine" && design.instruction && (
                    <p className="result-bar__change">Changed: {design.instruction}</p>
                  )}
                </div>
                <button type="button" className="secondary" onClick={download} disabled={generating}>
                  Download image
                </button>
              </div>
              <RefineBox mode={design.mode} busy={generating} onApply={applyChange} cost={me?.costs.refine} />
              <ReelPanel
                key={`reel-${design.id}`}
                designId={design.id}
                fileStem={`9gear-atelier-${design.style}`}
                disabled={generating}
              />
              <WalkthroughPanel
                key={`walk-${design.id}`}
                cost={me?.costs.walkthrough}
                lengths={me?.walkthrough?.options}
                defaultSeconds={me?.walkthrough?.default}
                designId={design.id}
                fileStem={`9gear-atelier-${design.style}`}
                disabled={generating}
              />
              <DecorListPanel
                key={design.id}
                cost={me?.costs.items}
                designId={design.id}
                fileStem={`9gear-atelier-${design.style}`}
                disabled={generating}
              />
              <QuotePanel key={`quote-${design.id}`} designId={design.id} disabled={generating} />
              <ShareLinks key={`share-${design.id}`} designId={design.id} />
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
              {design && (
                <div className="history__compare">
                  <label className="field">
                    <span className="field__label">Compare this version with</span>
                    <select value={compareId} onChange={(e) => setCompareId(e.target.value)}>
                      <option value="">Choose a version…</option>
                      {history
                        .filter((h) => h.id !== design.id)
                        .map((h) => (
                          <option key={h.id} value={h.id}>
                            {itemLabel(h)}
                          </option>
                        ))}
                    </select>
                  </label>
                  {compareId && history.some((h) => h.id === compareId) && (
                    <CompareSlider
                      before={fileUrl(history.find((h) => h.id === compareId)!.image_url)}
                      after={fileUrl(design.image_url)}
                      afterAlt="The version you are viewing"
                    />
                  )}
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
