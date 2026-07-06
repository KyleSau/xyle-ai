import type { ImageArtifact, ImageGenerationResult } from "./types";

import { API_URL } from "./chat-api";



export async function generateImage(params: {

  prompt: string;

  conversationId?: string;

  provider?: string;

  width?: number;

  height?: number;

}): Promise<ImageGenerationResult> {

  const res = await fetch(`${API_URL}/api/image/generate`, {

    method: "POST",

    headers: { "Content-Type": "application/json" },

    body: JSON.stringify({

      prompt: params.prompt,

      conversation_id: params.conversationId,

      provider: params.provider,

      width: params.width ?? 1024,

      height: params.height ?? 1024,

    }),

  });

  const data = (await res.json()) as ImageGenerationResult & { detail?: string };

  if (!res.ok) {

    throw new Error(data.detail || data.error || `Request failed (${res.status})`);

  }

  if (!data.ok) {

    throw new Error(data.error || "Image generation failed");

  }

  return data;

}



export function imageArtifactUrl(artifact: ImageArtifact): string {

  const path = artifact.preview_url || artifact.download_url;

  if (path.startsWith("http")) return path;

  return `${API_URL}${path}`;

}


