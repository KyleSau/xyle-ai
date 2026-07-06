import * as React from "react";
import { cn } from "@/lib/utils";

export function Badge({
  className,
  variant = "default",
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { variant?: "default" | "outline" | "secondary" }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium",
        variant === "default" && "bg-emerald-900/50 text-emerald-300",
        variant === "outline" && "border border-zinc-700 text-zinc-300",
        variant === "secondary" && "bg-zinc-800 text-zinc-300",
        className,
      )}
      {...props}
    />
  );
}
