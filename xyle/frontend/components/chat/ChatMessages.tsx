"use client";

import { memo, useEffect, useMemo, useRef } from "react";
import { ChatMessage } from "@/components/chat/ChatMessage";
import { EmptyState } from "@/components/chat/EmptyState";
import type { ChatMessage as ChatMessageType, ResponseModifier } from "@/lib/types";

type ChatMessagesProps = {
  messages: ChatMessageType[];
  isGenerating: boolean;
  streamingMessageId?: string | null;
  onEditUserMessage: (messageId: string, content: string) => void;
  onRetryFromMessage: (messageId: string) => void;
  onRegenerate3D?: (prompt: string) => void;
  onRegenerateImage?: (prompt: string) => void;
  onMessageAction?: (messageId: string, modifier: ResponseModifier) => void;
  onPromptSelect: (prompt: string) => void;
  devMode?: boolean;
  model?: string;
  provider?: string;
};

function ChatMessagesComponent({
  messages,
  isGenerating,
  streamingMessageId,
  onEditUserMessage,
  onRetryFromMessage,
  onRegenerate3D,
  onRegenerateImage,
  onMessageAction,
  onPromptSelect,
  devMode,
  model,
  provider,
}: ChatMessagesProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  // Whether we should keep pinning the view to the bottom. Stored in a ref so
  // streaming token updates don't fight a user who has scrolled up to read.
  const stickToBottomRef = useRef(true);
  const prevCountRef = useRef(0);

  // Stable reference unless messages actually change, so effects don't fire on
  // every unrelated parent re-render (e.g. typing in the composer).
  const visible = useMemo(() => messages.filter((m) => m.role !== "system"), [messages]);
  const hasMessages = visible.length > 0;

  // Track how close the user is to the bottom of the scroll container; once they
  // scroll up, auto-scroll pauses until they return near the bottom.
  useEffect(() => {
    const container = rootRef.current?.parentElement;
    if (!container) return;
    const handleScroll = () => {
      const distanceFromBottom = container.scrollHeight - container.scrollTop - container.clientHeight;
      stickToBottomRef.current = distanceFromBottom < 120;
    };
    handleScroll();
    container.addEventListener("scroll", handleScroll, { passive: true });
    return () => container.removeEventListener("scroll", handleScroll);
  }, [hasMessages]);

  useEffect(() => {
    // Always snap to the bottom when the user adds a new message of their own.
    const lastVisible = visible[visible.length - 1];
    if (visible.length > prevCountRef.current && lastVisible?.role === "user") {
      stickToBottomRef.current = true;
    }
    prevCountRef.current = visible.length;

    if (!stickToBottomRef.current) return;
    bottomRef.current?.scrollIntoView({ behavior: isGenerating ? "auto" : "smooth" });
  }, [isGenerating, streamingMessageId, visible]);

  if (!hasMessages) {
    return <EmptyState onPromptSelect={onPromptSelect} />;
  }

  return (
    <div ref={rootRef} className="mx-auto w-full max-w-3xl px-4 pb-6 pt-4">
      {visible.map((message) => {
        const isStreaming = isGenerating && message.id === streamingMessageId;
        return (
          <ChatMessage
            key={message.id}
            message={message}
            isStreaming={isStreaming}
            onEdit={
              message.role === "user"
                ? (content) => onEditUserMessage(message.id, content)
                : undefined
            }
            onRetry={message.role === "user" ? () => onRetryFromMessage(message.id) : undefined}
            onRegenerate3D={message.model3d && onRegenerate3D ? () => onRegenerate3D(message.model3d!.source_prompt) : undefined}
            onRegenerateImage={message.image && onRegenerateImage ? () => onRegenerateImage(message.image!.source_prompt) : undefined}
            onMessageAction={message.role === "assistant" && onMessageAction ? (modifier) => onMessageAction(message.id, modifier) : undefined}
            devMode={devMode}
            model={model}
            provider={provider}
          />
        );
      })}
      <div ref={bottomRef} />
    </div>
  );
}

export const ChatMessages = memo(ChatMessagesComponent);
