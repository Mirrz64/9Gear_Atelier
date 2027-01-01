"use client";

import type { ExtraOption } from "@/lib/api";

type Props = {
  options: ExtraOption[];
  value: string[];
  disabled?: boolean;
  onChange: (keys: string[]) => void;
};

const MAX = 6;

/** Lighting and drapery add-ons, as checkboxes grouped by type. */
export function ExtrasPicker({ options, value, disabled, onChange }: Props) {
  if (options.length === 0) return null;
  const groups = Array.from(new Set(options.map((o) => o.group)));
  const toggle = (key: string) =>
    onChange(value.includes(key) ? value.filter((k) => k !== key) : value.length < MAX ? [...value, key] : value);

  return (
    <div className="extras">
      {groups.map((group) => (
        <fieldset key={group} disabled={disabled}>
          <legend className="field__label">{group}</legend>
          {options
            .filter((o) => o.group === group)
            .map((o) => (
              <label key={o.key} className="extras__option">
                <input type="checkbox" checked={value.includes(o.key)} onChange={() => toggle(o.key)} disabled={!value.includes(o.key) && value.length >= MAX} /> {o.label}
              </label>
            ))}
        </fieldset>
      ))}
      <p className="field__help">Up to {MAX}. Each one is added to the design request.</p>
    </div>
  );
}
