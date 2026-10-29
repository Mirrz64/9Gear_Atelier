"use client";

import { useEffect, useRef, useState } from "react";

type Props = {
  file: string;
  label: string;
  className?: string;
  eager?: boolean;
};

/** A reveal reel that plays only while it's on screen, and not at all for people who prefer less motion. */
export function ReelCard({ file, label, className, eager }: Props) {
  const ref = useRef<HTMLVideoElement>(null);
  const [calm, setCalm] = useState(false);

  useEffect(() => {
    const video = ref.current;
    if (!video) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
    setCalm(reduce.matches);
    if (reduce.matches) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) video.play().catch(() => undefined);
        else video.pause();
      },
      { threshold: 0.4 },
    );
    observer.observe(video);
    return () => observer.disconnect();
  }, []);

  return (
    <video
      ref={ref}
      className={className}
      src={`/showcase/${file}.mp4`}
      poster={`/showcase/${file}.jpg`}
      muted
      loop
      playsInline
      controls={calm}
      preload={eager ? "auto" : "none"}
      aria-label={label}
    />
  );
}
