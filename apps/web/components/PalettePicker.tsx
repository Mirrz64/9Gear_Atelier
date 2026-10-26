"use client";

import { useEffect, useState } from "react";
import { ApiError, extractColours, MAX_CUSTOM_COLOURS, type Palette } from "@/lib/api";

type Props = {
  palettes: Palette[];
  value: string;
  custom: string[];
  disabled?: boolean;
  onChange: (key: string) => void;
  onCustomChange: (colours: string[]) => void;
};

export function PalettePicker({ palettes, value, custom, disabled, onChange, onCustomChange }: Props) {
  const [fabric, setFabric] = useState<string | null>(null);
  const [matching, setMatching] = useState(false);
  const [fabricError, setFabricError] = useState<string | null>(null);

  useEffect(() => () => {
    if (fabric) URL.revokeObjectURL(fabric);
  }, [fabric]);

  async function matchFabric(file: File | undefined) {
    if (!file) return;
    setMatching(true);
    setFabricError(null);
    try {
      const colours = await extractColours(file);
      if (colours.length === 0) throw new ApiError("No clear colours found in that photo.", 422);
      setFabric(URL.createObjectURL(file));
      onCustomChange(colours.map((c) => c.hex));
      onChange("custom");
    } catch (err) {
      setFabricError(err instanceof ApiError ? err.message : "The colours couldn't be read from that photo.");
    } finally {
      setMatching(false);
    }
  }

  const options = [
    { key: "auto", name: "Auto", dots: [] as string[] },
    ...palettes.map((p) => ({ key: p.key, name: p.name, dots: p.colours.map((c) => c.hex) })),
    { key: "custom", name: "My colours", dots: custom },
  ];

  return (
    <div className="palette">
      <fieldset className="palette__grid" disabled={disabled}>
        <legend className="visually-hidden">Colour palette</legend>
        {options.map((option) => (
          <label key={option.key} className={`palette__option${value === option.key ? " is-selected" : ""}`}>
            <input
              type="radio"
              name="palette"
              value={option.key}
              checked={value === option.key}
              onChange={() => onChange(option.key)}
              className="visually-hidden"
            />
            <span className={`palette__dots${option.key === "auto" ? " palette__dots--auto" : ""}`} aria-hidden="true">
              {option.dots.map((hex, i) => (
                <span key={`${hex}-${i}`} style={{ background: hex }} />
              ))}
            </span>
            <span className="palette__name">{option.name}</span>
          </label>
        ))}
      </fieldset>

      <div className="fabric">
        <input
          id="fabric"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="visually-hidden"
          disabled={disabled || matching}
          onChange={(e) => {
            matchFabric(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <label htmlFor="fabric" className={`fabric__button${disabled || matching ? " is-disabled" : ""}`}>
          {matching ? "Reading the colours…" : "Match aso-ebi or fabric"}
        </label>
        <span className="field__help">Photograph the fabric in daylight and the decor will follow its colours.</span>
      </div>
      {fabricError && <p className="field__help is-error">{fabricError}</p>}

      {value === "auto" && <p className="field__help">The designer picks colours that suit the style and the room&apos;s light.</p>}

      {value === "custom" && (
        <div className="custom">
          {fabric ? (
            <div className="fabric__matched">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={fabric} alt="Your fabric" />
              <p className="field__help">Colours taken from your fabric. Adjust any of them below.</p>
            </div>
          ) : (
            <p className="field__help">Pick up to {MAX_CUSTOM_COLOURS} main colours. Neutrals are added only where needed.</p>
          )}
          <div className="custom__row">
            {custom.map((hex, i) => (
              <div key={i} className="custom__colour">
                <input
                  type="color"
                  value={hex}
                  disabled={disabled}
                  aria-label={`Colour ${i + 1}`}
                  onChange={(e) => onCustomChange(custom.map((c, j) => (j === i ? e.target.value.toUpperCase() : c)))}
                />
                <span className="custom__hex">{hex}</span>
                {custom.length > 1 && (
                  <button
                    type="button"
                    className="text-button"
                    disabled={disabled}
                    onClick={() => onCustomChange(custom.filter((_, j) => j !== i))}
                  >
                    Remove
                  </button>
                )}
              </div>
            ))}
            {custom.length < MAX_CUSTOM_COLOURS && (
              <button
                type="button"
                className="custom__add"
                disabled={disabled}
                onClick={() => onCustomChange([...custom, "#C8A55A"])}
              >
                Add colour
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
