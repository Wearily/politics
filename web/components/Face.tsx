"use client";

import { useEffect, useRef, useState } from "react";
import { initials } from "../lib/format";
import { photoFiles } from "../lib/photo";

// A person's photo, or their initials when there is none or it will not load.
// Only the photo at the top of a person's own page is fetched right away;
// the rest wait until they are nearly in view.
export function Face({ photo, name, size, big = false }: { photo: string | null | undefined; name: string; size: number; big?: boolean }) {
  const [broken, setBroken] = useState<string | null>(null);
  const image = useRef<HTMLImageElement>(null);
  useEffect(() => {      // it may have failed before this script was running
    if (photo && image.current?.complete && image.current.naturalWidth === 0) setBroken(photo);
  }, [photo]);
  const look = big ? "face big" : "face";
  if (!photo || broken === photo) return <span className={`${look} none`} aria-hidden="true">{initials(name)}</span>;
  return <img ref={image} className={look} {...photoFiles(photo, size)} alt="" width={size} height={size} decoding="async"
              loading={big ? "eager" : "lazy"} onError={() => setBroken(photo)} />;
}
