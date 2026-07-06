"use client";



import { Download, ExternalLink, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";

import type { ImageArtifact } from "@/lib/types";

import { imageArtifactUrl } from "@/lib/image-api";



type ImageArtifactCardProps = {

  artifact: ImageArtifact;

  onRegenerate?: () => void;

};



export function ImageArtifactCard({ artifact, onRegenerate }: ImageArtifactCardProps) {

  const isMock = artifact.metadata?.mock;

  const imageUrl = imageArtifactUrl(artifact);



  return (

    <div className="mt-4 overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900/40">

      <div className="border-b border-zinc-800 px-4 py-3">

        <div className="flex flex-wrap items-center gap-2">

          <span className="font-medium text-zinc-100">Generated image</span>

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

        {/* eslint-disable-next-line @next/next/no-img-element */}

        <img src={imageUrl} alt={artifact.source_prompt} className="max-h-[480px] w-full rounded-lg object-contain bg-zinc-950" />

      </div>



      <div className="flex flex-wrap gap-2 border-t border-zinc-800 px-4 py-3">

        <a

          href={imageUrl}

          download={`image-${artifact.id.slice(0, 8)}.${artifact.format}`}

          className="inline-flex h-8 items-center rounded-lg bg-zinc-800 px-3 text-xs font-medium text-zinc-100 hover:bg-zinc-700"

        >

          <Download className="mr-1.5 h-3.5 w-3.5" />

          Download

        </a>

        <a

          href={imageUrl}

          target="_blank"

          rel="noreferrer"

          className="inline-flex h-8 items-center rounded-lg px-3 text-xs font-medium text-zinc-300 hover:bg-zinc-800"

        >

          <ExternalLink className="mr-1.5 h-3.5 w-3.5" />

          Open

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


