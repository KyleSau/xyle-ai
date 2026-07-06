"use client";

import { useMemo, useState } from "react";
import { MoreHorizontal, Pencil, Search, SquarePen, Trash2, User, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuItem } from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import type { ChatSession } from "@/lib/types";
import { cn } from "@/lib/utils";
import { searchSessions, sortSessionsByUpdated } from "@/lib/chat-store";

type ChatSidebarProps = {
  sessions: ChatSession[];
  activeSessionId: string;
  open: boolean;
  onClose: () => void;
  onSelectSession: (id: string) => void;
  onNewChat: () => void;
  onRenameSession: (id: string, title: string) => void;
  onDeleteSession: (id: string) => void;
};

export function ChatSidebar({
  sessions,
  activeSessionId,
  open,
  onClose,
  onSelectSession,
  onNewChat,
  onRenameSession,
  onDeleteSession,
}: ChatSidebarProps) {
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [renameTarget, setRenameTarget] = useState<ChatSession | null>(null);
  const [renameValue, setRenameValue] = useState("");

  const filtered = useMemo(
    () => sortSessionsByUpdated(searchSessions(sessions, query)),
    [sessions, query],
  );

  function openRename(session: ChatSession) {
    setRenameTarget(session);
    setRenameValue(session.title);
  }

  return (
    <>
      {open && <div className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={onClose} />}

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-[260px] flex-col bg-[var(--sidebar)] transition-transform lg:static lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        )}
      >
        <div className="flex items-center justify-between px-3 py-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-zinc-700 text-xs font-semibold text-white">
            X
          </div>
          <Button variant="ghost" size="icon" className="h-8 w-8 text-zinc-400 lg:hidden" onClick={onClose}>
            <X className="h-4 w-4" />
          </Button>
        </div>

        <div className="space-y-1 px-2">
          <button type="button" className="sidebar-item" onClick={onNewChat}>
            <SquarePen className="h-4 w-4 shrink-0" />
            New chat
          </button>
          <button
            type="button"
            className="sidebar-item"
            onClick={() => setSearchOpen((v) => !v)}
          >
            <Search className="h-4 w-4 shrink-0" />
            Search chats
          </button>
        </div>

        {searchOpen && (
          <div className="px-3 pt-2">
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search…"
              className="h-9 border-zinc-700 bg-zinc-900/80 text-sm"
              autoFocus
            />
          </div>
        )}

        <div className="mt-4 flex-1 overflow-y-auto px-2 pb-3">
          <div className="px-3 pb-2 text-xs font-medium text-zinc-500">Recents</div>
          {filtered.length === 0 ? (
            <div className="px-3 py-4 text-xs text-zinc-600">No chats yet</div>
          ) : (
            filtered.map((session) => (
              <div
                key={session.id}
                className={cn(
                  "group mb-0.5 flex items-center rounded-lg",
                  session.id === activeSessionId ? "bg-zinc-800" : "hover:bg-zinc-800/60",
                )}
              >
                <button
                  type="button"
                  className="min-w-0 flex-1 truncate px-3 py-2.5 text-left text-sm text-zinc-300"
                  onClick={() => {
                    onSelectSession(session.id);
                    onClose();
                  }}
                >
                  {session.title}
                </button>

                <DropdownMenu
                  align="end"
                  trigger={
                    <Button
                      variant="ghost"
                      size="icon"
                      className="mr-1 h-7 w-7 shrink-0 opacity-0 group-hover:opacity-100"
                      aria-label="Session actions"
                    >
                      <MoreHorizontal className="h-4 w-4" />
                    </Button>
                  }
                >
                  <DropdownMenuItem onSelect={() => openRename(session)}>
                    <span className="inline-flex items-center gap-2">
                      <Pencil className="h-3.5 w-3.5" />
                      Rename
                    </span>
                  </DropdownMenuItem>
                  <DropdownMenuItem destructive onSelect={() => onDeleteSession(session.id)}>
                    <span className="inline-flex items-center gap-2">
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete
                    </span>
                  </DropdownMenuItem>
                </DropdownMenu>
              </div>
            ))
          )}
        </div>

        <div className="border-t border-zinc-800 p-3">
          <div className="flex items-center gap-3 rounded-lg px-2 py-2 hover:bg-zinc-800/60">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-violet-600 text-xs font-medium text-white">
              <User className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <div className="truncate text-sm text-zinc-200">Local user</div>
              <div className="text-xs text-zinc-500">Xyle 1.0</div>
            </div>
          </div>
        </div>
      </aside>

      <Dialog
        open={!!renameTarget}
        onOpenChange={(open) => !open && setRenameTarget(null)}
        title="Rename chat"
        footer={
          <>
            <Button variant="ghost" onClick={() => setRenameTarget(null)}>
              Cancel
            </Button>
            <Button
              onClick={() => {
                if (renameTarget && renameValue.trim()) {
                  onRenameSession(renameTarget.id, renameValue.trim());
                  setRenameTarget(null);
                }
              }}
            >
              Save
            </Button>
          </>
        }
      >
        <Input value={renameValue} onChange={(e) => setRenameValue(e.target.value)} autoFocus />
      </Dialog>
    </>
  );
}
