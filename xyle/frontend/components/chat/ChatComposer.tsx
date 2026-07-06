"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUp, Bot, Box, Globe, ImageIcon, Paperclip, Plus, Search, Square, Telescope } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AttachmentChips } from "@/components/chat/AttachmentChips";
import type { ChatAttachment, ChatSession, WebSearchMode } from "@/lib/types";
import { cn } from "@/lib/utils";

type ChatComposerProps = {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  isGenerating: boolean;
  session: ChatSession;
  onSessionChange: (patch: Partial<ChatSession>) => void;
  onCreate3DModel?: () => void;
  onCreateImage?: () => void;
  onAddPhotosFiles?: () => void;
  onWebSearch?: () => void;
  attachments?: ChatAttachment[];
  onRemoveAttachment?: (fileId: string) => void;
  onDeepResearch?: () => void;
  onOpenAgent?: () => void;
  disabled?: boolean;
};

const WEB_SEARCH_LABEL: Record<WebSearchMode, string> = {
  off: "Search off",
  on: "Search on",
  auto: "Search auto",
};

export function ChatComposer({
  value,
  onChange,
  onSend,
  onStop,
  isGenerating,
  session,
  onSessionChange,
  onCreate3DModel,
  onCreateImage,
  onAddPhotosFiles,
  onWebSearch,
  attachments = [],
  onRemoveAttachment,
  onDeepResearch,
  onOpenAgent,
  disabled,
}: ChatComposerProps) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [value]);

  useEffect(() => {
    function onDocClick(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!isGenerating && (value.trim() || attachments.length)) onSend();
    }
  }

  function cycleWebSearchMode() {
    const modes: WebSearchMode[] = ["auto", "on", "off"];
    const idx = modes.indexOf(session.webSearchMode ?? "auto");
    onSessionChange({ webSearchMode: modes[(idx + 1) % modes.length] });
  }

  return (
    <div className="bg-[var(--main)] px-4 pb-4 pt-2">
      <div className="mx-auto w-full max-w-3xl">
        <div className="composer-shell">
          <div className="min-w-0">
            <AttachmentChips attachments={attachments} onRemove={onRemoveAttachment} />
            <textarea
              ref={ref}
              value={value}
              onChange={(e) => onChange(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask anything"
              rows={1}
              disabled={disabled}
              className="composer-input"
            />
          </div>

          <div className="flex items-center gap-1">
          <div className="relative" ref={menuRef}>
            <Button
              variant="ghost"
              size="icon"
              className="mb-0.5 h-9 w-9 shrink-0 rounded-full text-zinc-400 hover:bg-zinc-700/80 hover:text-zinc-200"
              aria-label="Add"
              onClick={() => setMenuOpen((v) => !v)}
              disabled={disabled || isGenerating}
            >
              <Plus className="h-5 w-5" />
            </Button>
            {menuOpen && (
              <div className="absolute bottom-11 left-0 z-20 min-w-[220px] overflow-hidden rounded-xl border border-zinc-700 bg-[#2a2a2a] py-1 shadow-xl">
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-zinc-200 hover:bg-zinc-700/80"
                  onClick={() => {
                    setMenuOpen(false);
                    onAddPhotosFiles?.();
                  }}
                >
                  <Paperclip className="h-4 w-4 text-sky-400" />
                  Add Photos &amp; Files
                </button>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-zinc-200 hover:bg-zinc-700/80"
                  onClick={() => {
                    setMenuOpen(false);
                    onWebSearch?.();
                  }}
                >
                  <Search className="h-4 w-4 text-emerald-400" />
                  Web Search
                </button>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-zinc-200 hover:bg-zinc-700/80"
                  onClick={() => {
                    setMenuOpen(false);
                    onDeepResearch?.();
                  }}
                >
                  <Telescope className="h-4 w-4 text-amber-400" />
                  Deep Research
                </button>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-zinc-200 hover:bg-zinc-700/80"
                  onClick={() => {
                    setMenuOpen(false);
                    onOpenAgent?.();
                  }}
                >
                  <Bot className="h-4 w-4 text-violet-400" />
                  Agent Mode
                </button>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-zinc-200 hover:bg-zinc-700/80"
                  onClick={() => {
                    setMenuOpen(false);
                    onCreateImage?.();
                  }}
                >
                  <ImageIcon className="h-4 w-4 text-violet-400" />
                  Create Image
                </button>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-zinc-200 hover:bg-zinc-700/80"
                  onClick={() => {
                    setMenuOpen(false);
                    onCreate3DModel?.();
                  }}
                >
                  <Box className="h-4 w-4 text-sky-400" />
                  Create 3D Model
                </button>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={cycleWebSearchMode}
            className={cn(
              "mb-1 flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1.5 text-xs hover:bg-zinc-700/80",
              session.webSearchMode === "on"
                ? "bg-emerald-500/20 text-emerald-300"
                : session.webSearchMode === "off"
                  ? "text-zinc-500"
                  : "text-zinc-300",
            )}
            title="Search Web mode"
          >
            <Globe className="h-3.5 w-3.5" />
            {WEB_SEARCH_LABEL[session.webSearchMode ?? "auto"]}
          </button>

          <div className="ml-auto flex items-center gap-1">
            {isGenerating ? (
              <Button
                variant="ghost"
                size="icon"
                className="mb-0.5 h-9 w-9 shrink-0 rounded-full bg-zinc-100 text-zinc-900 hover:bg-white"
                onClick={onStop}
                aria-label="Stop generating"
              >
                <Square className="h-4 w-4 fill-current" />
              </Button>
            ) : (
              <Button
                size="icon"
                className={cn(
                  "mb-0.5 h-9 w-9 shrink-0 rounded-full",
                  value.trim() || attachments.length ? "bg-zinc-100 text-zinc-900 hover:bg-white" : "bg-zinc-600 text-zinc-400 hover:bg-zinc-600",
                )}
                onClick={onSend}
                disabled={disabled || (!value.trim() && attachments.length === 0)}
                aria-label="Send message"
              >
                <ArrowUp className="h-4 w-4" />
              </Button>
            )}
          </div>
          </div>
        </div>

        <p className="mt-2 text-center text-xs text-zinc-500">Xyle can make mistakes. Check important info.</p>
      </div>
    </div>
  );
}
