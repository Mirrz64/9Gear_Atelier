"use client";

import { useState } from "react";

type Props = {
  before: string;
  after: string;
  afterAlt: string;
};

export function CompareSlider({ before, after, afterAlt }: Props) {
  const [position, setPosition] = useState(50);

  return (
    <div className="compare">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={after} alt={afterAlt} className="compare__after" />
      <div className="compare__before" style={{ clipPath: `inset(0 ${100 - position}% 0 0)` }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={before} alt="Original photo" />
      </div>
      <span className="compare__tag compare__tag--before">Before</span>
      <span className="compare__tag compare__tag--after">After</span>
      <input
        type="range"
        min={0}
        max={100}
        value={position}
        onChange={(e) => setPosition(Number(e.target.value))}
        aria-label="Drag to compare the original photo and the design"
        className="compare__range"
      />
      <span className="compare__handle" style={{ left: `${position}%` }} aria-hidden="true" />
    </div>
  );
}
