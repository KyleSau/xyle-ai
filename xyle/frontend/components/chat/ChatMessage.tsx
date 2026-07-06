"use client";

import { memo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";
import { Check, Copy, Pencil, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import type { ChatMessage as ChatMessageType, ResponseModifier } from "@/lib/types";
import { CodeAgentPanel } from "@/components/chat/CodeAgentPanel";
import { MessageActions } from "@/components/chat/MessageActions";
import { ResponseDebugPanel } from "@/components/chat/ResponseDebugPanel";
import { WebSearchDebugPanel } from "@/components/chat/WebSearchPanel";
import { RetrievalStatus } from "@/components/chat/RetrievalPanel";
import { SourcesFooter } from "@/components/chat/SourcesFooter";
import { MessageAttachments } from "@/components/chat/AttachmentChips";
import { ThinkingBlock } from "@/components/chat/ThinkingBlock";
import { ContextDebugPanel } from "@/components/chat/ContextDebugPanel";
import { ImageArtifactCard } from "@/components/chat/ImageArtifactCard";
import { Model3DArtifactCard } from "@/components/chat/Model3DArtifactCard";
import { cn, copyToClipboard } from "@/lib/utils";

type ChatMessageProps = {
  message: ChatMessageType;
  isStreaming?: boolean;
  onCopy?: () => void;
  onEdit?: (content: string) => void;
  onRetry?: () => void;
  onRegenerate3D?: (prompt: string) => void;
  onRegenerateImage?: (prompt: string) => void;
  onMessageAction?: (modifier: ResponseModifier) => void;
  devMode?: boolean;
  model?: string;
  provider?: string;
};

const LANGUAGE_LABELS: Record<string, string> = {
  js: "JavaScript",
  jsx: "JavaScript",
  ts: "TypeScript",
  tsx: "TypeScript",
  py: "Python",
  python: "Python",
  rb: "Ruby",
  sh: "Shell",
  bash: "Bash",
  zsh: "Shell",
  json: "JSON",
  yaml: "YAML",
  yml: "YAML",
  html: "HTML",
  css: "CSS",
  scss: "SCSS",
  sql: "SQL",
  go: "Go",
  rs: "Rust",
  rust: "Rust",
  java: "Java",
  c: "C",
  cpp: "C++",
  cs: "C#",
  php: "PHP",
  md: "Markdown",
  text: "Text",
  plaintext: "Text",
};

function CodeBlock({ language = "text", code }: { language?: string; code: string }) {
  const [copied, setCopied] = useState(false);
  const label = LANGUAGE_LABELS[language.toLowerCase()] ?? language;

  async function handleCopy() {
    const ok = await copyToClipboard(code);
    if (ok) {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  }

  return (
    <div className="my-4 overflow-hidden rounded-xl border border-zinc-700/40 bg-[#0d0d0d] text-sm">
      <div className="flex items-center justify-between border-b border-zinc-700/40 bg-[#2f2f2f] px-4 py-1.5">
        <span className="select-none text-xs font-medium text-zinc-300">{label}</span>
        <button
          type="button"
          onClick={handleCopy}
          className="flex items-center gap-1.5 text-xs text-zinc-300 transition-colors hover:text-white"
          aria-label={copied ? "Copied" : "Copy code"}
        >
          {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
          {copied ? "Copied!" : "Copy code"}
        </button>
      </div>
      <SyntaxHighlighter
        language={language}
        style={oneDark}
        PreTag="div"
        customStyle={{
          margin: 0,
          background: "transparent",
          padding: "1rem",
          fontSize: "13px",
          lineHeight: 1.6,
        }}
        codeTagProps={{
          style: {
            fontFamily:
              "var(--font-mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace)",
          },
        }}
      >
        {code}
      </SyntaxHighlighter>
    </div>
  );
}

function ChatMessageComponent({
  message,
  isStreaming,
  onEdit,
  onRetry,
  onRegenerate3D,
  onRegenerateImage,
  onMessageAction,
  devMode,
  model,
  provider,
}: ChatMessageProps) {
  const [copied, setCopied] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(message.content);
  const isUser = message.role === "user";
  const isAssistant = message.role === "assistant";

  async function handleCopy() {
    const ok = await copyToClipboard(message.content);
    if (ok) {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    }
  }

  function saveEdit() {
    const trimmed = draft.trim();
    if (trimmed && onEdit) {
      onEdit(trimmed);
      setEditing(false);
    }
  }

  return (
    <div className={cn("group w-full py-4", isUser ? "flex justify-end" : "flex justify-start")}>
      <div className={cn("relative max-w-3xl", isUser ? "w-auto" : "w-full")}>
        <div
          className={cn(
            "rounded-2xl px-4 py-3",
            isUser && "rounded-[20px] bg-[#2f2f2f] px-4 py-2.5 text-zinc-100",
            isAssistant && "bg-transparent text-zinc-100",
            message.role === "tool" && "border border-zinc-800 bg-zinc-900/50 text-zinc-300",
          )}
        >
          {editing ? (
            <div className="space-y-2">
              <Textarea value={draft} onChange={(e) => setDraft(e.target.value)} rows={4} />
              <div className="flex gap-2">
                <Button size="sm" onClick={saveEdit}>
                  Save & resend
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
                  Cancel
                </Button>
              </div>
            </div>
          ) : isAssistant || message.role === "tool" ? (
            <div className="prose-xyle">
              {isAssistant && isStreaming && message.statusMessage && (
                <div className="mb-2 flex items-center gap-2 text-xs text-zinc-400">
                  <span className="inline-flex h-1.5 w-1.5 animate-pulse rounded-full bg-sky-400" />
                  {message.statusMessage}
                </div>
              )}
              {isAssistant && isStreaming && message.retrieval && <RetrievalStatus retrieval={message.retrieval} />}
              {isAssistant && (Boolean(message.thinking?.trim()) || (isStreaming && !message.content.trim())) && (
                <ThinkingBlock
                  thinking={(message.thinking || "").trim()}
                  isStreaming={Boolean(isStreaming)}
                />
              )}
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  code({ className, children, ...props }) {
                    const match = /language-(\w+)/.exec(className || "");
                    const code = String(children).replace(/\n$/, "");
                    const inline = !match && !code.includes("\n");
                    if (inline) {
                      return (
                        <code className="rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[13px] text-zinc-200" {...props}>
                          {children}
                        </code>
                      );
                    }
                    return <CodeBlock language={match?.[1] || "text"} code={code} />;
                  },
                  a({ href, children }) {
                    return (
                      <a href={href} target="_blank" rel="noreferrer" className="text-sky-400 underline underline-offset-2">
                        {children}
                      </a>
                    );
                  },
                }}
              >
                {message.content || (isStreaming ? "" : "")}
              </ReactMarkdown>
              {isAssistant && !isStreaming && (message.retrieval || message.webSearch) && (
                <SourcesFooter
                  retrieval={message.retrieval}
                  webSearch={message.webSearch}
                  devMode={devMode}
                />
              )}
              {message.codeAgent && <CodeAgentPanel result={message.codeAgent} />}
              {message.contextDebug && <ContextDebugPanel debug={message.contextDebug} />}
              {message.model3d && (
                <Model3DArtifactCard
                  artifact={message.model3d}
                  timeline={message.model3dTimeline}
                  onRegenerate={onRegenerate3D ? () => onRegenerate3D(message.model3d!.source_prompt) : undefined}
                />
              )}
              {message.image && (
                <ImageArtifactCard
                  artifact={message.image}
                  onRegenerate={onRegenerateImage ? () => onRegenerateImage(message.image!.source_prompt) : undefined}
                />
              )}
              {isAssistant && message.content.trim() && onMessageAction && (
                <MessageActions
                  onAction={onMessageAction}
                  finishReason={message.generation?.finish_reason}
                  disabled={Boolean(isStreaming)}
                />
              )}
              {devMode && isAssistant && (
                <>
                  <ResponseDebugPanel generation={message.generation} model={model} provider={provider} />
                  <WebSearchDebugPanel webSearch={message.webSearch} />
                </>
              )}
            </div>
          ) : (
            <div>
              {message.attachments && message.attachments.length > 0 && (
                <MessageAttachments attachments={message.attachments} />
              )}
              <p className="whitespace-pre-wrap text-sm leading-relaxed">{message.content}</p>
            </div>
          )}
        </div>

        {!editing && (
          <div
            className={cn(
              "mt-2 flex gap-1 transition-opacity",
              // Keep assistant actions (copy + read aloud) visible so the
              // read button is easy to find; user actions stay hover-only.
              isUser ? "justify-end opacity-0 group-hover:opacity-100" : "justify-start opacity-100",
            )}
          >
            <Button variant="ghost" size="icon" className="h-7 w-7 shrink-0" onClick={handleCopy} aria-label={copied ? "Copied" : "Copy message"}>
              {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            </Button>
            {isUser && onEdit && (
              <Button
                variant="ghost"
                size="icon"
                className="h-7 w-7 shrink-0"
                aria-label="Edit message"
                onClick={() => {
                  setDraft(message.content);
                  setEditing(true);
                }}
              >
                <Pencil className="h-3.5 w-3.5" />
              </Button>
            )}
            {isUser && onRetry && (
              <Button variant="ghost" size="icon" className="h-7 w-7 shrink-0" onClick={onRetry} aria-label="Retry">
                <RotateCcw className="h-3.5 w-3.5" />
              </Button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// Re-rendering a message re-runs Markdown + syntax highlighting, which is
// expensive. Only re-render when something that actually affects THIS message
// changes. The per-message callbacks close over a stable message id, so their
// identity changing every parent render (e.g. while typing in the composer)
// must NOT trigger a re-render.
export const ChatMessage = memo(ChatMessageComponent, (prev, next) => {
  return (
    prev.message === next.message &&
    prev.isStreaming === next.isStreaming &&
    prev.devMode === next.devMode &&
    prev.model === next.model &&
    prev.provider === next.provider
  );
});
