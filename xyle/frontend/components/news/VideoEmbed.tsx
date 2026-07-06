"use client";

import { useState } from "react";
import { Play } from "lucide-react";
import type { NewsVideo } from "@/lib/news-api";
import { StoryImage } from "@/components/news/StoryImage";

/** Click-to-load YouTube embed. Shows a thumbnail until the user opts in. */
export function VideoEmbed({ video, compact }: { video: NewsVideo; compact?: boolean }) {
  const [playing, setPlaying] = useState(false);

  if (playing) {
    return (
      <div className="relative aspect-video w-full overflow-hidden rounded-xl border border-zinc-800 bg-black">
        <iframe
          src={`${video.embed_url}?autoplay=1`}
          title={video.title}
          allow="accelerated-encoding; autoplay; encrypted-media; picture-in-picture"
          allowFullScreen
          className="absolute inset-0 h-full w-full"
        />
      </div>
    );
  }

  return (
    <button
      type="button"
      onClick={() => setPlaying(true)}
      className="group relative block aspect-video w-full overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900 text-left"
      aria-label={`Play video: ${video.title}`}
    >
      <StoryImage
        src={video.thumbnail_url}
        alt={video.title}
        className="absolute inset-0 h-full w-full object-cover opacity-90 transition group-hover:opacity-100"
      />
      <span className="absolute inset-0 flex items-center justify-center">
        <span className="flex h-12 w-12 items-center justify-center rounded-full bg-red-600/90 text-white shadow-lg transition group-hover:scale-110">
          <Play className="h-5 w-5 translate-x-0.5 fill-current" />
        </span>
      </span>
      <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/80 to-transparent p-2">
        <span className={`line-clamp-2 font-medium text-white ${compact ? "text-xs" : "text-sm"}`}>{video.title}</span>
        {video.channel_name && <span className="mt-0.5 block text-[11px] text-zinc-300">{video.channel_name}</span>}
      </span>
    </button>
  );
}
