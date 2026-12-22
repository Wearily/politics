"use client";

import { useEffect } from "react";

const SIZE = 64;

// The person's photo as the browser tab's icon, cut to a circle like the one
// on the page. A site that does not let its photos be drawn on gets its photo
// used as it is. Leaving the page puts the site's own icon back.
export function TabIcon({ photo }: { photo: string }) {
  useEffect(() => {
    let left = false;
    const own = document.createElement("link");
    own.rel = "icon";
    const put = (href: string, type?: string) => {
      if (left) return;
      own.href = href;
      if (type) own.type = type;
      // Browsers disagree on which of several icons wins, so the site's own steps aside.
      document.querySelectorAll<HTMLLinkElement>('link[rel="icon"]').forEach((link) => { if (link !== own) link.rel = "site-icon"; });
      document.head.append(own);
    };
    const image = new Image();
    image.crossOrigin = "anonymous";
    image.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = SIZE;
      const pen = canvas.getContext("2d");
      if (!pen) return;
      pen.beginPath();
      pen.arc(SIZE / 2, SIZE / 2, SIZE / 2, 0, 2 * Math.PI);
      pen.clip();
      const side = Math.min(image.naturalWidth, image.naturalHeight);      // the top of a tall photo, where the face is
      pen.drawImage(image, (image.naturalWidth - side) / 2, 0, side, side, 0, 0, SIZE, SIZE);
      put(canvas.toDataURL("image/png"), "image/png");
    };
    image.onerror = () => {
      const plain = new Image();
      plain.onload = () => put(photo);
      plain.src = photo;
    };
    const start = () => { image.src = photo; };
    // After the page itself: an icon is never worth slowing it down for.
    if (document.readyState === "complete") start(); else window.addEventListener("load", start, { once: true });
    return () => {
      left = true;
      window.removeEventListener("load", start);
      own.remove();
      document.querySelectorAll<HTMLLinkElement>('link[rel="site-icon"]').forEach((link) => { link.rel = "icon"; });
    };
  }, [photo]);
  return null;
}
