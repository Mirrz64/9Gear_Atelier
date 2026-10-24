"use client";

import type { Mode } from "@/lib/api";

const OPTIONS: { value: Mode; label: string }[] = [
  { value: "interior", label: "Interior" },
  { value: "event", label: "Event" },
];

type Props = {
  value: Mode;
  disabled?: boolean;
  onChange: (mode: Mode) => void;
};

export function ModeToggle({ value, disabled, onChange }: Props) {
  return (
    <fieldset className="toggle" disabled={disabled}>
      <legend className="visually-hidden">Project type</legend>
      {OPTIONS.map((option) => (
        <label key={option.value} className={`toggle__option${value === option.value ? " is-on" : ""}`}>
          <input
            type="radio"
            name="mode"
            value={option.value}
            checked={value === option.value}
            onChange={() => onChange(option.value)}
            className="visually-hidden"
          />
          {option.label}
        </label>
      ))}
    </fieldset>
  );
}
