"use client";

import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

type ThinkingBlockProps = {
  thinking: string;
  isStreaming?: boolean;
};

function InlineDots() {
  return (
    <span className="inline-flex items-center gap-0.5 pl-1" aria-hidden>
      <span className="typing-dot inline-block h-1 w-1 rounded-full bg-zinc-500 [animation-delay:0ms]" />
      <span className="typing-dot inline-block h-1 w-1 rounded-full bg-zinc-500 [animation-delay:150ms]" />
      <span className="typing-dot inline-block h-1 w-1 rounded-full bg-zinc-500 [animation-delay:300ms]" />
    </span>
  );
}

export function ThinkingBlock({ thinking, isStreaming }: ThinkingBlockProps) {
  const [expanded, setExpanded] = useState(Boolean(isStreaming));

  useEffect(() => {
    if (isStreaming) setExpanded(true);
    if (!isStreaming && thinking) setExpanded(false);
  }, [isStreaming, thinking]);

  if (!thinking.trim() && !isStreaming) return null;

  return (
    <div className="mb-3 rounded-xl border border-zinc-800/80 bg-zinc-900/35">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-zinc-400 hover:text-zinc-300"
        aria-expanded={expanded}
      >
        <ChevronRight className={cn("h-4 w-4 shrink-0 transition-transform", expanded && "rotate-90")} />
        <span className="font-medium">Thinking</span>
        {isStreaming && !thinking.trim() && <InlineDots />}
        {isStreaming && thinking.trim() && <InlineDots />}
      </button>
      {expanded && thinking.trim() && (
        <div className="max-h-56 overflow-y-auto border-t border-zinc-800/80 px-3 py-2 text-xs leading-relaxed text-zinc-500 whitespace-pre-wrap">
          {thinking}
          {isStreaming && <InlineDots />}
        </div>
      )}
    </div>
  );
}
