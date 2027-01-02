"use client";

import { useEffect, useState } from "react";
import { photoBlob } from "@/lib/fashion";

/** Shows a photo that only its owner may load. `version` changes when the photo does. */
export function PrivatePhoto({ path, version, alt, className }: {
  path: string;
  version: number | null;
  alt: string;
  className?: string;
}) {
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    setUrl(null);
    if (!version) return;
    let live = true;
    let made: string | null = null;
    photoBlob(path)
      .then((blob) => {
        if (!live) return;
        made = URL.createObjectURL(blob);
        setUrl(made);
      })
      .catch(() => {});
    return () => {
      live = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [path, version]);

  // eslint-disable-next-line @next/next/no-img-element
  return url ? <img src={url} alt={alt} className={className} /> : <div className={className} role="img" aria-label={alt} />;
}
