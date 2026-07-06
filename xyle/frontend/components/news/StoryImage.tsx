"use client";

import { useState } from "react";

type StoryImageProps = {
  src?: string | null;
  alt: string;
  className?: string;
};

/** Plain <img> with graceful failure: hides itself if the remote image 404s. */
export function StoryImage({ src, alt, className }: StoryImageProps) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) return null;
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={alt}
      loading="lazy"
      onError={() => setFailed(true)}
      className={className}
    />
  );
}
