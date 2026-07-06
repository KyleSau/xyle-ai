"use client";

import { useState } from "react";
import { Box } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

type Create3DModelModalProps = {
  open: boolean;
  onClose: () => void;
  onSubmit: (prompt: string) => void;
  isGenerating?: boolean;
};

export function Create3DModelModal({ open, onClose, onSubmit, isGenerating }: Create3DModelModalProps) {
  const [prompt, setPrompt] = useState("");

  if (!open) return null;

  function handleSubmit() {
    const trimmed = prompt.trim();
    if (!trimmed || isGenerating) return;
    onSubmit(trimmed);
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-4 sm:items-center">
      <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-[#212121] p-4 shadow-xl">
        <div className="mb-3 flex items-center gap-2">
          <Box className="h-5 w-5 text-sky-400" />
          <h2 className="text-base font-medium text-zinc-100">Create 3D Model</h2>
        </div>
        <p className="mb-3 text-sm text-zinc-400">Describe the 3D model you want. Xyle will generate a `.glb` artifact you can preview and download.</p>
        <Textarea
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="A low-poly treasure chest with gold trim, game-ready"
          rows={4}
          disabled={isGenerating}
          className="mb-4"
        />
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose} disabled={isGenerating}>
            Cancel
          </Button>
          <Button onClick={handleSubmit} disabled={isGenerating || !prompt.trim()}>
            {isGenerating ? "Generating…" : "Generate"}
          </Button>
        </div>
      </div>
    </div>
  );
}
