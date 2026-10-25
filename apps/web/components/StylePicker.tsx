"use client";

import { useMemo, useState } from "react";
import type { Style } from "@/lib/api";
import { swatchFor } from "@/lib/swatches";

const ALL = "All";

type Props = {
  styles: Style[];
  value: string;
  disabled?: boolean;
  onChange: (key: string) => void;
};

export function StylePicker({ styles, value, disabled, onChange }: Props) {
  const groups = useMemo(() => Array.from(new Set(styles.map((s) => s.group).filter(Boolean))), [styles]);
  const [group, setGroup] = useState(ALL);
  const shown = group === ALL ? styles : styles.filter((s) => s.group === group);

  return (
    <div className="picker">
      {groups.length > 1 && (
        <div className="filters" role="group" aria-label="Filter styles">
          {[ALL, ...groups].map((g) => (
            <button
              key={g}
              type="button"
              className={`filter${g === group ? " is-on" : ""}`}
              aria-pressed={g === group}
              onClick={() => setGroup(g)}
            >
              {g}
            </button>
          ))}
        </div>
      )}
      <fieldset className="swatches" disabled={disabled}>
        <legend className="visually-hidden">Style</legend>
        {shown.map((style) => {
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
    </div>
  );
}
