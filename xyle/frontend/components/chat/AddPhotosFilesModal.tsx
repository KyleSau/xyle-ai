"use client";

import { useRef, useState } from "react";
import { FileText, ImageIcon, Paperclip, Upload, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { UploadedFileMeta } from "@/lib/files-api";
import { uploadFile } from "@/lib/files-api";

type AddPhotosFilesModalProps = {
  open: boolean;
  onClose: () => void;
  onAdd: (files: UploadedFileMeta[]) => void;
  isBusy?: boolean;
};

export function AddPhotosFilesModal({ open, onClose, onAdd, isBusy }: AddPhotosFilesModalProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [items, setItems] = useState<UploadedFileMeta[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  async function handleFiles(selected: FileList | null) {
    if (!selected?.length) return;
    setUploading(true);
    setError(null);
    try {
      const uploaded: UploadedFileMeta[] = [];
      for (const file of Array.from(selected)) {
        uploaded.push(await uploadFile(file));
      }
      setItems((prev) => [...prev, ...uploaded]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  function handleClose() {
    setItems([]);
    setError(null);
    onClose();
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-4 sm:items-center">
      <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-[#212121] p-4 shadow-xl">
        <div className="mb-1 flex items-center gap-2">
          <Paperclip className="h-4 w-4 text-sky-400" />
          <h2 className="text-base font-medium text-zinc-100">Add Photos &amp; Files</h2>
        </div>
        <p className="mb-4 text-sm text-zinc-400">
          Upload photos or documents (PDF, TXT, Markdown). Attach them to your message, then ask Xyle to describe or summarize them.
        </p>

        <button
          type="button"
          disabled={uploading || isBusy}
          onClick={() => inputRef.current?.click()}
          className="flex w-full flex-col items-center justify-center rounded-xl border border-dashed border-zinc-700 bg-zinc-900/50 px-4 py-8 text-sm text-zinc-400 transition hover:border-zinc-600 hover:bg-zinc-900"
        >
          <Upload className="mb-2 h-6 w-6 text-zinc-500" />
          {uploading ? "Uploading…" : "Choose photos or files"}
        </button>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept="image/*,.pdf,.txt,.md,.markdown"
          className="hidden"
          onChange={(e) => void handleFiles(e.target.files)}
        />

        {items.length > 0 && (
          <ul className="mt-4 space-y-2">
            {items.map((item) => (
              <li key={item.file_id} className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-900/60 px-3 py-2">
                {item.kind === "image" ? (
                  <ImageIcon className="h-4 w-4 shrink-0 text-violet-400" />
                ) : (
                  <FileText className="h-4 w-4 shrink-0 text-amber-400" />
                )}
                <span className="min-w-0 flex-1 truncate text-sm text-zinc-200">{item.filename}</span>
                <button
                  type="button"
                  className="text-zinc-500 hover:text-zinc-300"
                  aria-label={`Remove ${item.filename}`}
                  onClick={() => setItems((prev) => prev.filter((f) => f.file_id !== item.file_id))}
                >
                  <X className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
        )}

        {error && <p className="mt-3 text-sm text-red-400">{error}</p>}

        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={handleClose} disabled={uploading || isBusy}>
            Cancel
          </Button>
          <Button
            disabled={uploading || isBusy || items.length === 0}
            onClick={() => {
              onAdd(items);
              setItems([]);
              setError(null);
              onClose();
            }}
          >
            Add to message
          </Button>
        </div>
      </div>
    </div>
  );
}
