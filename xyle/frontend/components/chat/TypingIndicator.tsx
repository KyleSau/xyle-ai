"use client";

export function TypingIndicator() {
  return (
    <div className="flex items-center gap-1.5 py-4" aria-label="Assistant is typing">
      <span className="typing-dot h-2 w-2 rounded-full bg-zinc-400 [animation-delay:0ms]" />
      <span className="typing-dot h-2 w-2 rounded-full bg-zinc-400 [animation-delay:150ms]" />
      <span className="typing-dot h-2 w-2 rounded-full bg-zinc-400 [animation-delay:300ms]" />
    </div>
  );
}
