"use client";

import { MAX_CUSTOM_COLOURS, type Palette } from "@/lib/api";

type Props = {
  palettes: Palette[];
  value: string;
  custom: string[];
  disabled?: boolean;
  onChange: (key: string) => void;
  onCustomChange: (colours: string[]) => void;
};

export function PalettePicker({ palettes, value, custom, disabled, onChange, onCustomChange }: Props) {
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

      {value === "auto" && <p className="field__help">The designer picks colours that suit the style and the room&apos;s light.</p>}

      {value === "custom" && (
        <div className="custom">
          <p className="field__help">Pick up to {MAX_CUSTOM_COLOURS} main colours. Neutrals are added only where needed.</p>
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
