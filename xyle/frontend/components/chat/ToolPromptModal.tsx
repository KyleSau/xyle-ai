"use client";

import { useState } from "react";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";

type ToolPromptModalProps = {
  open: boolean;
  title: string;
  description: string;
  placeholder: string;
  submitLabel: string;
  onClose: () => void;
  onSubmit: (prompt: string) => void;
  isGenerating?: boolean;
};

export function ToolPromptModal({
  open,
  title,
  description,
  placeholder,
  submitLabel,
  onClose,
  onSubmit,
  isGenerating,
}: ToolPromptModalProps) {
  const [prompt, setPrompt] = useState("");

  if (!open) return null;

  function handleSubmit() {
    const trimmed = prompt.trim();
    if (!trimmed || isGenerating) return;
    onSubmit(trimmed);
    setPrompt("");
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-4 sm:items-center">
      <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-[#212121] p-4 shadow-xl">
        <h2 className="mb-1 text-base font-medium text-zinc-100">{title}</h2>
        <p className="mb-3 text-sm text-zinc-400">{description}</p>
        <Textarea
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder={placeholder}
          rows={4}
          disabled={isGenerating}
          className="mb-4"
        />
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose} disabled={isGenerating}>
            Cancel
          </Button>
          <Button onClick={handleSubmit} disabled={isGenerating || !prompt.trim()}>
            {isGenerating ? "Working…" : submitLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
