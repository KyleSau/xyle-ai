"use client";

import { FileText, X } from "lucide-react";
import type { ChatAttachment } from "@/lib/types";
import { fileContentUrl } from "@/lib/files-api";

type AttachmentChipsProps = {
  attachments: ChatAttachment[];
  onRemove?: (fileId: string) => void;
};

export function AttachmentChips({ attachments, onRemove }: AttachmentChipsProps) {
  if (attachments.length === 0) return null;

  return (
    <div className="mb-2 flex flex-wrap gap-2 px-1">
      {attachments.map((file) => (
        <div
          key={file.file_id}
          className="flex max-w-full items-center gap-2 rounded-full border border-zinc-700 bg-zinc-800/80 py-1 pl-1 pr-2 text-xs text-zinc-200"
        >
          {file.kind === "image" ? (
            <img
              src={fileContentUrl(file.file_id)}
              alt={file.filename}
              className="h-7 w-7 rounded-full object-cover"
            />
          ) : (
            <span className="flex h-7 w-7 items-center justify-center rounded-full bg-zinc-700">
              <FileText className="h-3.5 w-3.5 text-amber-300" />
            </span>
          )}
          <span className="max-w-[140px] truncate">{file.filename}</span>
          {onRemove && (
            <button
              type="button"
              className="text-zinc-500 hover:text-zinc-200"
              aria-label={`Remove ${file.filename}`}
              onClick={() => onRemove(file.file_id)}
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

export function MessageAttachments({ attachments }: { attachments: ChatAttachment[] }) {
  if (!attachments.length) return null;

  return (
    <div className="mb-3 flex flex-wrap gap-2">
      {attachments.map((file) =>
        file.kind === "image" ? (
          <a
            key={file.file_id}
            href={fileContentUrl(file.file_id)}
            target="_blank"
            rel="noreferrer"
            className="block overflow-hidden rounded-xl border border-zinc-700"
          >
            <img src={fileContentUrl(file.file_id)} alt={file.filename} className="max-h-48 max-w-xs object-cover" />
          </a>
        ) : (
          <div
            key={file.file_id}
            className="flex items-center gap-2 rounded-xl border border-zinc-700 bg-zinc-900/60 px-3 py-2 text-sm text-zinc-300"
          >
            <FileText className="h-4 w-4 text-amber-300" />
            {file.filename}
          </div>
        ),
      )}
    </div>
  );
}
