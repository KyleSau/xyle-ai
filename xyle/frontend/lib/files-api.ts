import { API_URL, formatApiError } from "@/lib/chat-api";

export type UploadedFileMeta = {
  file_id: string;
  filename: string;
  source_type: string;
  kind: "image" | "document";
  status: string;
  chunk_count?: number;
  preview_url: string;
};

export type FileAnalyzeResult = {
  ok: boolean;
  answer: string;
  question: string;
  files: UploadedFileMeta[];
};

export function fileContentUrl(fileId: string): string {
  return `${API_URL}/api/files/${fileId}/content`;
}

export async function uploadFile(file: File): Promise<UploadedFileMeta> {
  const form = new FormData();
  form.append("file", file);
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/files/upload`, {
      method: "POST",
      body: form,
    });
  } catch {
    throw new Error(`Could not reach the Xyle backend at ${API_URL}. Is it running on port 8000?`);
  }
  const text = await res.text();
  let data: Record<string, unknown> = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = {};
  }
  if (!res.ok) {
    throw new Error(formatApiError(text) || String(data.detail || data.error || "Upload failed"));
  }
  return {
    file_id: String(data.file_id),
    filename: String(data.filename),
    source_type: String(data.source_type),
    kind: data.kind as UploadedFileMeta["kind"],
    status: String(data.status),
    chunk_count: typeof data.chunk_count === "number" ? data.chunk_count : undefined,
    preview_url: String(data.preview_url || `/api/files/${data.file_id}/content`),
  };
}

export async function analyzeFiles(fileIds: string[], question?: string): Promise<FileAnalyzeResult> {
  const res = await fetch(`${API_URL}/api/files/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ file_ids: fileIds, question: question?.trim() || undefined }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || data.error || "Analysis failed");
  return data;
}
