"use client";

import { ChevronDown, Menu, Settings2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { SettingsPanel } from "@/components/chat/SettingsPanel";
import type { ChatSession } from "@/lib/types";
import { useState } from "react";

type ChatHeaderProps = {
  session: ChatSession;
  onOpenSidebar: () => void;
  onSessionChange: (patch: Partial<ChatSession>) => void;
};

export function ChatHeader({ session, onOpenSidebar, onSessionChange }: ChatHeaderProps) {
  const [settingsOpen, setSettingsOpen] = useState(false);

  return (
    <>
      <header className="sticky top-0 z-20 grid h-12 grid-cols-3 items-center bg-[var(--main)] px-3">
        <div className="flex justify-start">
          <Button variant="ghost" size="icon" className="h-9 w-9 text-zinc-400 lg:hidden" onClick={onOpenSidebar}>
            <Menu className="h-5 w-5" />
          </Button>
        </div>

        <button
          type="button"
          className="flex items-center justify-center gap-1 rounded-lg px-3 py-1.5 text-sm font-medium text-zinc-200 hover:bg-zinc-800/60"
          onClick={() => setSettingsOpen(true)}
        >
          Xyle 1.0
          <ChevronDown className="h-4 w-4 text-zinc-500" />
        </button>

        <div className="flex justify-end">
          <Button
            variant="ghost"
            size="icon"
            className="h-9 w-9 text-zinc-400"
            onClick={() => setSettingsOpen(true)}
            aria-label="Settings"
          >
            <Settings2 className="h-4 w-4" />
          </Button>
        </div>
      </header>

      <Dialog open={settingsOpen} onOpenChange={setSettingsOpen} title="Chat settings">
        <SettingsPanel
          session={session}
          onChange={onSessionChange}
        />
      </Dialog>
    </>
  );
}
