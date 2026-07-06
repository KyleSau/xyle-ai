import { StoryImage } from "@/components/news/StoryImage";

type SourceCardProps = {
  title: string;
  url: string;
  publisher?: string;
  imageUrl?: string | null;
};

export function SourceCard({ title, url, publisher, imageUrl }: SourceCardProps) {
  let host = "";
  try {
    host = new URL(url).hostname.replace(/^www\./, "");
  } catch {
    host = url;
  }
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="flex gap-3 overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900/40 p-3 transition hover:border-zinc-700"
    >
      {imageUrl && (
        <StoryImage
          src={imageUrl}
          alt={title}
          className="h-16 w-16 shrink-0 rounded-lg object-cover"
        />
      )}
      <div className="min-w-0">
        <div className="line-clamp-2 text-sm font-medium text-zinc-100">{title}</div>
        {publisher && <div className="mt-1 text-xs text-zinc-500">{publisher}</div>}
        <div className="mt-1 truncate text-xs text-sky-400">{host}</div>
      </div>
    </a>
  );
}
