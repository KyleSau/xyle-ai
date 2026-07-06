"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Lock, ShieldCheck } from "lucide-react";
import { cn } from "@/lib/utils";
import { useLock } from "@/components/security/LockProvider";
import { Dialog } from "@/components/ui/dialog";
import { ScreenLockSettings } from "@/components/security/ScreenLockSettings";

const LINKS = [
  { href: "/", label: "Chat" },
  { href: "/news", label: "News" },
  { href: "/video", label: "Video" },
  { href: "/debug/llm", label: "Debug" },
];

export function XyleNav() {
  const pathname = usePathname();
  const { isLockable, lock } = useLock();
  const [securityOpen, setSecurityOpen] = useState(false);
  return (
    <header className="sticky top-0 z-40 border-b border-zinc-800 bg-[#0b0b0c]/95 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4">
        <Link href="/" className="text-sm font-semibold tracking-wide text-zinc-100">
          Xyle
        </Link>
        <nav className="flex items-center gap-1">
          {LINKS.map((link) => {
            const active = link.href === "/" ? pathname === "/" : pathname.startsWith(link.href);
            return (
              <Link
                key={link.href}
                href={link.href}
                className={cn(
                  "rounded-lg px-3 py-1.5 text-sm transition",
                  active ? "bg-zinc-800 text-white" : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200",
                )}
              >
                {link.label}
              </Link>
            );
          })}
          <button
            type="button"
            onClick={() => setSecurityOpen(true)}
            title="Set PIN / screen lock"
            aria-label="Security and PIN settings"
            className="ml-1 flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm text-zinc-400 transition hover:bg-zinc-900 hover:text-zinc-200"
          >
            <ShieldCheck className="h-4 w-4" />
            <span className="hidden sm:inline">Security</span>
          </button>
          {isLockable ? (
            <button
              type="button"
              onClick={lock}
              title="Lock now"
              aria-label="Lock now"
              className="rounded-lg px-2 py-1.5 text-zinc-400 transition hover:bg-zinc-900 hover:text-zinc-200"
            >
              <Lock className="h-4 w-4" />
            </button>
          ) : null}
        </nav>
      </div>

      <Dialog open={securityOpen} onOpenChange={setSecurityOpen} title="Security">
        <ScreenLockSettings />
      </Dialog>
    </header>
  );
}
