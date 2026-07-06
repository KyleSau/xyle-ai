import { API_URL } from "./chat-api";
import type { Model3DArtifact, Model3DGenerationResult } from "./types";

export async function generateTextTo3D(params: {
  prompt: string;
  conversationId?: string;
  provider?: string;
  format?: string;
  options?: Record<string, unknown>;
}): Promise<Model3DGenerationResult> {
  const res = await fetch(`${API_URL}/api/3d/text-to-3d`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      prompt: params.prompt,
      conversation_id: params.conversationId,
      provider: params.provider ?? "hunyuan3d",
      format: params.format ?? "glb",
      options: params.options ?? { style: "game_asset", polycount: "medium", texture: true },
    }),
  });
  const data = (await res.json()) as Model3DGenerationResult & { detail?: string };
  if (!res.ok) {
    throw new Error(data.detail || (data as { error?: string }).error || `Request failed (${res.status})`);
  }
  return data;
}

export function artifactFileUrl(artifact: Model3DArtifact): string {
  const path = artifact.preview_url || artifact.download_url;
  if (path.startsWith("http")) return path;
  return `${API_URL}${path}`;
}

export function artifactDownloadUrl(artifact: Model3DArtifact): string {
  const path = artifact.download_url || artifact.preview_url;
  if (path.startsWith("http")) return path;
  return `${API_URL}${path}`;
}
