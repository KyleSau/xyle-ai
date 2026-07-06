"use client";

import dynamic from "next/dynamic";
import { Download, ExternalLink, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Model3DArtifact, Model3DTimelineStep } from "@/lib/types";
import { artifactDownloadUrl, artifactFileUrl } from "@/lib/model3d-api";

const ModelViewer = dynamic(() => import("@/components/chat/ModelViewer").then((m) => m.ModelViewer), {
  ssr: false,
  loading: () => <div className="flex h-72 items-center justify-center rounded-xl border border-zinc-800 bg-zinc-900/60 text-sm text-zinc-400">Loading viewer…</div>,
});

type Model3DArtifactCardProps = {
  artifact: Model3DArtifact;
  timeline?: Model3DTimelineStep[];
  onRegenerate?: () => void;
};

export function Model3DArtifactCard({ artifact, timeline, onRegenerate }: Model3DArtifactCardProps) {
  const name = artifact.metadata?.name || `model-${artifact.id.slice(0, 8)}`;
  const isMock = artifact.metadata?.mock;
  const fileUrl = artifactFileUrl(artifact);
  const downloadUrl = artifactDownloadUrl(artifact);

  return (
    <div className="mt-4 overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900/40">
      <div className="border-b border-zinc-800 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-zinc-100">{name}</span>
          {isMock && (
            <span className="rounded-full bg-amber-950/60 px-2 py-0.5 text-[10px] uppercase tracking-wide text-amber-300">
              Mock / Dev
            </span>
          )}
          <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-[10px] uppercase text-zinc-400">{artifact.format}</span>
        </div>
        <p className="mt-1 text-xs text-zinc-500">Prompt: {artifact.source_prompt}</p>
        <p className="text-xs text-zinc-500">Provider: {artifact.provider}</p>
      </div>

      <div className="p-3">
        <ModelViewer url={fileUrl} />
      </div>

      {timeline && timeline.length > 0 && (
        <div className="border-t border-zinc-800 px-4 py-2 text-xs text-zinc-500">
          {timeline.map((step, i) => (
            <div key={`${step.step}-${i}`}>
              • {step.step}
              {step.provider ? ` (${step.provider})` : ""}
              {step.error ? `: ${step.error}` : ""}
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap gap-2 border-t border-zinc-800 px-4 py-3">
        <a
          href={downloadUrl}
          download={`${name}.${artifact.format}`}
          className="inline-flex h-8 items-center rounded-lg bg-zinc-800 px-3 text-xs font-medium text-zinc-100 hover:bg-zinc-700"
        >
          <Download className="mr-1.5 h-3.5 w-3.5" />
          Download
        </a>
        <a
          href={fileUrl}
          target="_blank"
          rel="noreferrer"
          className="inline-flex h-8 items-center rounded-lg px-3 text-xs font-medium text-zinc-300 hover:bg-zinc-800"
        >
          <ExternalLink className="mr-1.5 h-3.5 w-3.5" />
          Open in Studio
        </a>
        {onRegenerate && (
          <Button size="sm" variant="ghost" onClick={onRegenerate}>
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
            Regenerate
          </Button>
        )}
      </div>
    </div>
  );
}
