"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

type SliderProps = {
  value: number;
  onValueChange: (value: number) => void;
  min?: number;
  max?: number;
  step?: number;
  disabled?: boolean;
  className?: string;
};

export function Slider({
  value,
  onValueChange,
  min = 0,
  max = 1,
  step = 0.1,
  disabled,
  className,
}: SliderProps) {
  return (
    <input
      type="range"
      min={min}
      max={max}
      step={step}
      value={value}
      disabled={disabled}
      onChange={(e) => onValueChange(Number(e.target.value))}
      className={cn(
        "h-2 w-full cursor-pointer appearance-none rounded-full bg-zinc-800 accent-emerald-500 disabled:opacity-50",
        className,
      )}
    />
  );
}
