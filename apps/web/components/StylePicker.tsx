"use client";

import type { Style } from "@/lib/api";
import { swatchFor } from "@/lib/swatches";

type Props = {
  styles: Style[];
  value: string;
  disabled?: boolean;
  onChange: (key: string) => void;
};

export function StylePicker({ styles, value, disabled, onChange }: Props) {
  return (
    <fieldset className="swatches" disabled={disabled}>
      <legend className="visually-hidden">Style</legend>
      {styles.map((style) => {
        const [a, b, c] = swatchFor(style.key);
        const selected = style.key === value;
        return (
          <label key={style.key} className={`swatch${selected ? " is-selected" : ""}`}>
            <input
              type="radio"
              name="style"
              value={style.key}
              checked={selected}
              onChange={() => onChange(style.key)}
              className="visually-hidden"
            />
            <span className="swatch__fabric" aria-hidden="true">
              <span style={{ background: a }} />
              <span style={{ background: b }} />
              <span style={{ background: c }} />
            </span>
            <span className="swatch__name">{style.name}</span>
            <span className="swatch__details">{style.details}</span>
          </label>
        );
      })}
    </fieldset>
  );
}
