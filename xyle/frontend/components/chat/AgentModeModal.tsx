"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { approveAgent, cancelAgent, pollAgentJob, startAgent } from "@/lib/agent-api";
import type { AgentPermissionMode } from "@/lib/types";
import { Loader2, X } from "lucide-react";

type AgentModeModalProps = {
  open: boolean;
  onClose: () => void;
  permissionMode: AgentPermissionMode;
  maxSteps: number;
  conversationId?: string;
  onResult?: (goal: string, summary: string) => void;
};

export function AgentModeModal({
  open,
  onClose,
  permissionMode,
  maxSteps,
  conversationId,
  onResult,
}: AgentModeModalProps) {
  const [goal, setGoal] = useState("");
  const [jobId, setJobId] = useState<string | null>(null);
  const [status, setStatus] = useState<string>("idle");
  const [events, setEvents] = useState<Array<{ id: string; message: string; type: string }>>([]);
  const [pendingApproval, setPendingApproval] = useState<{ id: string; summary: string; tool: string } | null>(null);
  const [result, setResult] = useState<string>("");
  const stopRef = useRef<(() => void) | null>(null);

  const reset = useCallback(() => {
    stopRef.current?.();
    stopRef.current = null;
    setJobId(null);
    setStatus("idle");
    setEvents([]);
    setPendingApproval(null);
    setResult("");
  }, []);

  useEffect(() => {
    if (!open) reset();
  }, [open, reset]);

  async function handleStart() {
    const trimmed = goal.trim();
    if (!trimmed) return;
    reset();
    const { jobId: id } = await startAgent(trimmed, permissionMode, maxSteps, conversationId);
    setJobId(id);
    setStatus("running");
    stopRef.current = pollAgentJob(id, {
      onStatus: (s) => {
        const st = s as { status?: string; pending_approval?: { id: string; summary: string; tool: string } | null; result_summary?: string };
        setStatus(st.status || "running");
        setPendingApproval(st.pending_approval || null);
        if (st.result_summary) setResult(st.result_summary);
      },
      onEvents: (incoming) => setEvents((prev) => [...prev, ...(incoming as typeof events)]),
      onComplete: (s) => {
        const st = s as { status?: string; result_summary?: string };
        setStatus(st.status || "complete");
        if (st.result_summary) {
          setResult(st.result_summary);
          onResult?.(trimmed, st.result_summary);
        }
      },
    });
  }

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/70 p-2 sm:items-center sm:p-4">
      <div className="flex h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-zinc-800 bg-[#171717]">
        <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-3">
          <div>
            <h2 className="text-base font-medium text-zinc-100">Agent Mode</h2>
            <p className="text-xs text-zinc-500">Safe tool loop · {permissionMode} · max {maxSteps} steps</p>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose}><X className="h-4 w-4" /></Button>
        </div>

        <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[1fr_280px]">
          <div className="overflow-y-auto p-4">
            {!result ? (
              <>
                <Textarea value={goal} onChange={(e) => setGoal(e.target.value)} placeholder="What should the agent accomplish?" rows={4} disabled={status === "running"} />
                <div className="mt-3 flex gap-2">
                  {status === "idle" || status === "failed" ? (
                    <Button onClick={() => void handleStart()} disabled={!goal.trim()}>Start agent</Button>
                  ) : (
                    <Button variant="secondary" onClick={() => jobId && void cancelAgent(jobId)}>Stop</Button>
                  )}
                </div>
              </>
            ) : (
              <div className="prose-xyle rounded-xl border border-zinc-800 bg-zinc-950/40 p-4">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{result}</ReactMarkdown>
                <Button className="mt-3" variant="ghost" onClick={reset}>New task</Button>
              </div>
            )}

            {pendingApproval && (
              <div className="mt-4 rounded-xl border border-amber-700/40 bg-amber-950/20 p-3">
                <div className="text-sm font-medium text-amber-200">Approval required</div>
                <div className="mt-1 text-sm text-amber-100/90">{pendingApproval.summary}</div>
                <div className="mt-2 flex gap-2">
                  <Button size="sm" onClick={() => jobId && void approveAgent(jobId, pendingApproval.id, true)}>Approve</Button>
                  <Button size="sm" variant="secondary" onClick={() => jobId && void approveAgent(jobId, pendingApproval.id, false)}>Deny</Button>
                </div>
              </div>
            )}
          </div>

          <div className="border-t border-zinc-800 p-3 lg:border-l lg:border-t-0">
            <div className="mb-2 flex items-center gap-2 text-sm capitalize text-zinc-300">
              {(status === "running" || status === "waiting_for_approval") && <Loader2 className="h-4 w-4 animate-spin text-sky-400" />}
              {status.replace(/_/g, " ")}
            </div>
            <div className="space-y-2 overflow-y-auto">
              {events.map((event) => (
                <div key={event.id} className="rounded-lg border border-zinc-800 bg-zinc-900/30 px-3 py-2 text-xs text-zinc-300">
                  {event.message}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
