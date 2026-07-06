export function YouTubeEmbed({ videoId, title }: { videoId: string; title?: string }) {
  return (
    <div className="aspect-video overflow-hidden rounded-2xl border border-zinc-800 bg-black">
      <iframe
        title={title || "YouTube video"}
        src={`https://www.youtube.com/embed/${videoId}`}
        className="h-full w-full"
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
        allowFullScreen
      />
    </div>
  );
}
