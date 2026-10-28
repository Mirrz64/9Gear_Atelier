"use client";

import { useState } from "react";
import { MAX_INSTRUCTION_CHARS, type Mode } from "@/lib/api";

const SUGGESTIONS: Record<Mode, string[]> = {
  interior: ["Add a tall plant in the corner", "Paint the walls deep green", "Swap the rug for a lighter one"],
  event: ["Add warm uplighting", "Change the florals to white roses", "Add a dance floor"],
};

type Props = {
  mode: Mode;
  busy: boolean;
  onApply: (instruction: string) => Promise<boolean>;
  cost?: number;
};

export function RefineBox({ mode, busy, onApply, cost }: Props) {
  const [text, setText] = useState("");
  const trimmed = text.trim();
  const canApply = trimmed.length >= 3 && !busy;

  return (
    <form
      className="refine"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!canApply) return;
        if (await onApply(trimmed)) setText("");
      }}
    >
      <label htmlFor="instruction" className="refine__label">
        Change something
      </label>
      <div className="refine__row">
        <input
          id="instruction"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={mode === "interior" ? "Make the sofa emerald green" : "Make the draping blush pink"}
          maxLength={MAX_INSTRUCTION_CHARS}
          disabled={busy}
          aria-describedby="instruction-help"
          className="refine__input"
        />
        <button type="submit" className="refine__apply" disabled={!canApply}>
          Apply change{cost ? ` (${cost} credit${cost === 1 ? "" : "s"})` : ""}
        </button>
      </div>
      <div className="refine__ideas">
        {SUGGESTIONS[mode].map((idea) => (
          <button key={idea} type="button" className="chip" disabled={busy} onClick={() => setText(idea)}>
            {idea}
          </button>
        ))}
      </div>
      <p id="instruction-help" className="refine__help">
        One change at a time works best. Everything else in the design stays as it is.
      </p>
    </form>
  );
}
