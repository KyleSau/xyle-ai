"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

type DropdownMenuProps = {
  trigger: React.ReactNode;
  children: React.ReactNode;
  align?: "start" | "end";
  className?: string;
};

export function DropdownMenu({ trigger, children, align = "end", className }: DropdownMenuProps) {
  const [open, setOpen] = React.useState(false);
  const ref = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  return (
    <div ref={ref} className={cn("relative inline-block", className)}>
      <div onClick={() => setOpen((v) => !v)}>{trigger}</div>
      {open && (
        <div
          className={cn(
            "absolute top-full z-50 mt-2 min-w-[180px] rounded-lg border border-zinc-700 bg-zinc-900 p-1 shadow-xl",
            align === "end" ? "right-0" : "left-0",
          )}
        >
          {React.Children.map(children, (child) => {
            if (!React.isValidElement<{ onSelect?: () => void }>(child)) return child;
            return React.cloneElement(child, {
              onSelect: () => {
                child.props.onSelect?.();
                setOpen(false);
              },
            });
          })}
        </div>
      )}
    </div>
  );
}

type DropdownMenuItemProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  onSelect?: () => void;
  destructive?: boolean;
};

export function DropdownMenuItem({
  className,
  onSelect,
  onClick,
  destructive,
  ...props
}: DropdownMenuItemProps) {
  return (
    <button
      type="button"
      className={cn(
        "flex w-full items-center rounded-md px-3 py-2 text-left text-sm text-zinc-200 hover:bg-zinc-800",
        destructive && "text-red-400 hover:text-red-300",
        className,
      )}
      onClick={(e) => {
        onClick?.(e);
        onSelect?.();
      }}
      {...props}
    />
  );
}
