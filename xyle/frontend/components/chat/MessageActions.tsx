"use client";

import { Button } from "@/components/ui/button";
import type { ResponseModifier } from "@/lib/types";

type MessageActionsProps = {
  onAction: (modifier: ResponseModifier) => void;
  finishReason?: string;
  disabled?: boolean;
};

export function MessageActions({ onAction, finishReason, disabled }: MessageActionsProps) {
  return (
    <div className="mt-2 flex flex-wrap gap-1">
      {finishReason === "length" && (
        <Button size="sm" variant="secondary" className="h-7 text-xs" disabled={disabled} onClick={() => onAction("continue")}>
          Continue
        </Button>
      )}
      <Button size="sm" variant="ghost" className="h-7 text-xs" disabled={disabled} onClick={() => onAction("expand")}>
        Expand
      </Button>
      <Button size="sm" variant="ghost" className="h-7 text-xs" disabled={disabled} onClick={() => onAction("more_detail")}>
        More detail
      </Button>
      <Button size="sm" variant="ghost" className="h-7 text-xs" disabled={disabled} onClick={() => onAction("step_by_step")}>
        Step-by-step
      </Button>
      <Button size="sm" variant="ghost" className="h-7 text-xs" disabled={disabled} onClick={() => onAction("examples")}>
        Examples
      </Button>
      <Button size="sm" variant="ghost" className="h-7 text-xs" disabled={disabled} onClick={() => onAction("practical")}>
        Make practical
      </Button>
      <Button size="sm" variant="ghost" className="h-7 text-xs" disabled={disabled} onClick={() => onAction("critique")}>
        Critique this
      </Button>
      <Button size="sm" variant="ghost" className="h-7 text-xs text-amber-300" disabled={disabled} onClick={() => onAction("regenerate_deeper")}>
        Regenerate deeper
      </Button>
    </div>
  );
}
