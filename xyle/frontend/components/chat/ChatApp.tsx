"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChatComposer } from "@/components/chat/ChatComposer";
import { ChatHeader } from "@/components/chat/ChatHeader";
import { ChatMessages } from "@/components/chat/ChatMessages";
import { ChatSidebar } from "@/components/chat/ChatSidebar";
import { AddPhotosFilesModal } from "@/components/chat/AddPhotosFilesModal";
import { Create3DModelModal } from "@/components/chat/Create3DModelModal";
import { CreateImageModal } from "@/components/chat/CreateImageModal";
import { DeepResearchModal } from "@/components/chat/DeepResearchModal";
import { AgentModeModal } from "@/components/chat/AgentModeModal";
import { ToolPromptModal } from "@/components/chat/ToolPromptModal";
import { sendChatMessage, deleteConversation } from "@/lib/chat-api";
import { analyzeFiles } from "@/lib/files-api";
import { generateImage } from "@/lib/image-api";
import { generateTextTo3D } from "@/lib/model3d-api";
import {
  createEmptySession,
  deleteSessionById,
  loadActiveSessionId,
  loadSessions,
  saveActiveSessionId,
  saveSessions,
  titleFromMessage,
  upsertSession,
} from "@/lib/chat-store";
import type { ChatAttachment, ChatMessage, ChatSession, ResponseDepth, ResponseMode, ResponseModifier, WebSearchMode } from "@/lib/types";
import { generateId } from "@/lib/utils";

export function ChatApp() {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string>("");
  const [composerValue, setComposerValue] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [streamingMessageId, setStreamingMessageId] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [hydrated, setHydrated] = useState(false);
  const [show3DModal, setShow3DModal] = useState(false);
  const [showImageModal, setShowImageModal] = useState(false);
  const [showWebSearchModal, setShowWebSearchModal] = useState(false);
  const [showDeepResearchModal, setShowDeepResearchModal] = useState(false);
  const [showAgentModal, setShowAgentModal] = useState(false);
  const [showPhotosFilesModal, setShowPhotosFilesModal] = useState(false);
  const [composerAttachments, setComposerAttachments] = useState<ChatAttachment[]>([]);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    let loaded = loadSessions();
    if (loaded.length === 0) {
      const session = createEmptySession();
      loaded = [session];
      saveSessions(loaded);
      saveActiveSessionId(session.id);
      setActiveSessionId(session.id);
    } else {
      const active = loadActiveSessionId();
      const exists = active && loaded.some((s) => s.id === active);
      setActiveSessionId(exists ? active! : loaded[0].id);
    }
    setSessions(loaded);
    setHydrated(true);
  }, []);

  const activeSession = useMemo(
    () => sessions.find((s) => s.id === activeSessionId) ?? sessions[0],
    [sessions, activeSessionId],
  );

  const persist = useCallback((nextSessions: ChatSession[], nextActiveId?: string) => {
    setSessions(nextSessions);
    saveSessions(nextSessions);
    if (nextActiveId) {
      setActiveSessionId(nextActiveId);
      saveActiveSessionId(nextActiveId);
    }
  }, []);

  const updateSession = useCallback(
    (sessionId: string, updater: (session: ChatSession) => ChatSession) => {
      setSessions((prev) => {
        const target = prev.find((s) => s.id === sessionId);
        if (!target) return prev;
        const updated = updater({ ...target, updatedAt: new Date().toISOString() });
        const next = upsertSession(prev, updated);
        saveSessions(next);
        return next;
      });
    },
    [],
  );

  const handleNewChat = useCallback(() => {
    const session = createEmptySession();
    persist([session, ...sessions], session.id);
    setComposerValue("");
    setComposerAttachments([]);
    setSidebarOpen(false);
  }, [persist, sessions]);

  const handleSelectSession = useCallback(
    (id: string) => {
      setActiveSessionId(id);
      saveActiveSessionId(id);
      setComposerValue("");
      setComposerAttachments([]);
    },
    [],
  );

  const handleRenameSession = useCallback(
    (id: string, title: string) => {
      updateSession(id, (s) => ({ ...s, title }));
    },
    [updateSession],
  );

  const handleDeleteSession = useCallback(
    (id: string) => {
      const target = sessions.find((s) => s.id === id);
      const backendId = target?.backendConversationId;
      if (backendId) {
        void deleteConversation(backendId).catch((err) => {
          console.error("Failed to delete conversation on backend", err);
        });
      }
      const remaining = deleteSessionById(sessions, id);
      if (remaining.length === 0) {
        const fresh = createEmptySession();
        persist([fresh], fresh.id);
        return;
      }
      const nextActive = activeSessionId === id ? remaining[0].id : activeSessionId;
      persist(remaining, nextActive);
    },
    [sessions, activeSessionId, persist],
  );

  const handleStop = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsGenerating(false);
    setStreamingMessageId(null);
  }, []);

  const runImageGeneration = useCallback(
    async (sessionId: string, prompt: string) => {
      const session = sessions.find((s) => s.id === sessionId);
      if (!session) return;

      setIsGenerating(true);

      const userMessage: ChatMessage = {
        id: generateId(),
        role: "user",
        content: `Create image: ${prompt}`,
        createdAt: new Date().toISOString(),
      };
      const assistantId = generateId();
      const assistantMessage: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: "Generating image…",
        createdAt: new Date().toISOString(),
      };

      updateSession(sessionId, (s) => ({
        ...s,
        title: s.messages.filter((m) => m.role === "user").length === 0 ? titleFromMessage(prompt) : s.title,
        messages: [...s.messages, userMessage, assistantMessage],
      }));

      try {
        const result = await generateImage({
          prompt,
          conversationId: session.backendConversationId,
        });

        updateSession(sessionId, (s) => ({
          ...s,
          messages: s.messages.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: result.assistant_message || result.message || "Image ready.",
                  image: result.artifact,
                }
              : m,
          ),
        }));
      } catch (error) {
        const message = error instanceof Error ? error.message : "Image generation failed.";
        updateSession(sessionId, (s) => ({
          ...s,
          messages: s.messages.map((m) =>
            m.id === assistantId ? { ...m, content: `Sorry, image generation failed.\n\n${message}` } : m,
          ),
        }));
      } finally {
        setIsGenerating(false);
        setShowImageModal(false);
      }
    },
    [sessions, updateSession],
  );

  const handleCreateImage = useCallback(
    (prompt: string) => {
      if (!activeSession || isGenerating) return;
      void runImageGeneration(activeSession.id, prompt);
    },
    [activeSession, isGenerating, runImageGeneration],
  );

  const run3DGeneration = useCallback(
    async (sessionId: string, prompt: string) => {
      const session = sessions.find((s) => s.id === sessionId);
      if (!session) return;

      setIsGenerating(true);

      const userMessage: ChatMessage = {
        id: generateId(),
        role: "user",
        content: `Create 3D model: ${prompt}`,
        createdAt: new Date().toISOString(),
      };
      const assistantId = generateId();
      const assistantMessage: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: "Generating 3D model…",
        createdAt: new Date().toISOString(),
      };

      updateSession(sessionId, (s) => ({
        ...s,
        title: s.messages.filter((m) => m.role === "user").length === 0 ? titleFromMessage(prompt) : s.title,
        messages: [...s.messages, userMessage, assistantMessage],
      }));

      try {
        const result = await generateTextTo3D({
          prompt,
          conversationId: session.backendConversationId,
        });

        updateSession(sessionId, (s) => ({
          ...s,
          backendConversationId: result.conversation_id ?? s.backendConversationId,
          messages: s.messages.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: result.message || "3D model ready.",
                  model3d: result.artifact,
                  model3dTimeline: result.timeline,
                }
              : m,
          ),
        }));
      } catch (error) {
        const message = error instanceof Error ? error.message : "3D generation failed.";
        updateSession(sessionId, (s) => ({
          ...s,
          messages: s.messages.map((m) =>
            m.id === assistantId ? { ...m, content: `Sorry, 3D generation failed.\n\n${message}` } : m,
          ),
        }));
      } finally {
        setIsGenerating(false);
        setShow3DModal(false);
      }
    },
    [sessions, updateSession],
  );

  const handleCreate3DModel = useCallback(
    (prompt: string) => {
      if (!activeSession || isGenerating) return;
      void run3DGeneration(activeSession.id, prompt);
    },
    [activeSession, isGenerating, run3DGeneration],
  );

  const runGeneration = useCallback(
    async (
      sessionId: string,
      messages: ChatMessage[],
      options?: {
        responseModifier?: ResponseModifier;
        responseDepth?: ResponseDepth;
        responseMode?: ResponseMode;
        webSearchMode?: WebSearchMode;
      },
    ) => {
      const session = sessions.find((s) => s.id === sessionId);
      if (!session) return;

      const assistantId = generateId();
      const assistantMessage: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: "",
        createdAt: new Date().toISOString(),
      };

      updateSession(sessionId, (s) => ({
        ...s,
        messages: [...messages, assistantMessage],
      }));

      setIsGenerating(true);
      setStreamingMessageId(assistantId);

      const controller = new AbortController();
      abortRef.current = controller;
      let finalText = "";

      try {
        const result = await sendChatMessage(
          {
            sessionId: session.id,
            messages,
            model: session.model,
            provider: session.provider,
            reasoningEffort: session.reasoningEffort,
            temperature: session.temperature,
            ragEnabled: session.ragEnabled,
            toolsEnabled: session.toolsEnabled,
            responseDepth: options?.responseDepth ?? session.responseDepth ?? "auto",
            responseMode: options?.responseMode ?? session.responseMode ?? "general",
            responseModifier: options?.responseModifier,
            devMode: session.devMode,
            webSearchMode: options?.webSearchMode ?? session.webSearchMode ?? "auto",
          },
          {
            onStatus: (_phase, message) => {
              updateSession(sessionId, (s) => ({
                ...s,
                messages: s.messages.map((m) =>
                  m.id === assistantId ? { ...m, statusMessage: message } : m,
                ),
              }));
            },
            onChunk: (_chunk, fullText) => {
              finalText = fullText;
              updateSession(sessionId, (s) => ({
                ...s,
                messages: s.messages.map((m) =>
                  m.id === assistantId ? { ...m, content: fullText, statusMessage: undefined } : m,
                ),
              }));
            },
            onThinking: (_chunk, fullThinking) => {
              updateSession(sessionId, (s) => ({
                ...s,
                messages: s.messages.map((m) =>
                  m.id === assistantId ? { ...m, thinking: fullThinking } : m,
                ),
              }));
            },
            onReplace: (fullText) => {
              finalText = fullText;
              updateSession(sessionId, (s) => ({
                ...s,
                messages: s.messages.map((m) =>
                  m.id === assistantId ? { ...m, content: fullText, statusMessage: undefined } : m,
                ),
              }));
            },
            onWebSearch: (webSearch) => {
              updateSession(sessionId, (s) => ({
                ...s,
                messages: s.messages.map((m) =>
                  m.id === assistantId ? { ...m, webSearch: { ...(m.webSearch || {}), ...webSearch } } : m,
                ),
              }));
            },
            onRetrieval: (retrieval) => {
              updateSession(sessionId, (s) => ({
                ...s,
                messages: s.messages.map((m) =>
                  m.id === assistantId ? { ...m, retrieval: { ...(m.retrieval || {}), ...retrieval } } : m,
                ),
              }));
            },
            onDone: (fullText, meta) => {
              finalText = fullText || finalText;
              updateSession(sessionId, (s) => ({
                ...s,
                backendConversationId: meta?.conversationId ?? s.backendConversationId,
                messages: s.messages.map((m) =>
                  m.id === assistantId
                    ? {
                        ...m,
                        content: finalText || m.content,
                        statusMessage: undefined,
                        codeAgent: meta?.codeAgent,
                        contextDebug: meta?.contextDebug,
                        generation: meta?.generation,
                        webSearch: meta?.webSearch ?? m.webSearch,
                        retrieval: meta?.retrieval ?? m.retrieval,
                      }
                    : m,
                ),
              }));
            },
            onError: () => {},
          },
          controller.signal,
          session.backendConversationId,
        );
        finalText = result.content || finalText;
        if (result.conversationId) {
          updateSession(sessionId, (s) => ({
            ...s,
            backendConversationId: result.conversationId,
          }));
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        const message = error instanceof Error ? error.message : "An error occurred.";
        updateSession(sessionId, (s) => ({
          ...s,
          messages: s.messages.map((m) =>
            m.id === assistantId
              ? { ...m, content: `Sorry, something went wrong.\n\n${message}` }
              : m,
          ),
        }));
      } finally {
        setIsGenerating(false);
        setStreamingMessageId(null);
        abortRef.current = null;
      }
    },
    [sessions, updateSession],
  );

  const appendUserMessageAndGenerate = useCallback(
    async (
      content: string,
      options?: {
        responseModifier?: ResponseModifier;
        responseDepth?: ResponseDepth;
        responseMode?: ResponseMode;
        webSearchMode?: WebSearchMode;
      },
    ) => {
      if (!activeSession || isGenerating) return;

      const userMessage: ChatMessage = {
        id: generateId(),
        role: "user",
        content,
        createdAt: new Date().toISOString(),
      };

      const nextMessages = [...activeSession.messages, userMessage];
      const isFirstUserMessage = activeSession.messages.filter((m) => m.role === "user").length === 0;

      updateSession(activeSession.id, (s) => ({
        ...s,
        title: isFirstUserMessage ? titleFromMessage(content) : s.title,
        messages: nextMessages,
      }));

      await runGeneration(activeSession.id, nextMessages, options);
    },
    [activeSession, isGenerating, runGeneration, updateSession],
  );

  const handleSend = useCallback(
    async (contentOverride?: string) => {
      if (!activeSession || isGenerating) return;
      const content = (contentOverride ?? composerValue).trim();
      const attachments = composerAttachments;
      if (!content && attachments.length === 0) return;

      if (attachments.length > 0) {
        const userContent =
          content ||
          (attachments.length === 1
            ? `Analyze this ${attachments[0].kind === "image" ? "photo" : "file"}.`
            : `Analyze these ${attachments.length} files.`);

        const userMessage: ChatMessage = {
          id: generateId(),
          role: "user",
          content: userContent,
          attachments,
          createdAt: new Date().toISOString(),
        };
        const assistantId = generateId();
        const assistantMessage: ChatMessage = {
          id: assistantId,
          role: "assistant",
          content: "Analyzing your files…",
          createdAt: new Date().toISOString(),
        };

        setComposerValue("");
        setComposerAttachments([]);

        const isFirstUserMessage = activeSession.messages.filter((m) => m.role === "user").length === 0;
        updateSession(activeSession.id, (s) => ({
          ...s,
          title: isFirstUserMessage ? titleFromMessage(userContent) : s.title,
          messages: [...s.messages, userMessage, assistantMessage],
        }));

        setIsGenerating(true);
        setStreamingMessageId(assistantId);
        try {
          const result = await analyzeFiles(
            attachments.map((a) => a.file_id),
            content || undefined,
          );
          updateSession(activeSession.id, (s) => ({
            ...s,
            messages: s.messages.map((m) =>
              m.id === assistantId ? { ...m, content: result.answer } : m,
            ),
          }));
        } catch (error) {
          const message = error instanceof Error ? error.message : "Analysis failed.";
          updateSession(activeSession.id, (s) => ({
            ...s,
            messages: s.messages.map((m) =>
              m.id === assistantId
                ? { ...m, content: `Sorry, I couldn't analyze those files.\n\n${message}` }
                : m,
            ),
          }));
        } finally {
          setIsGenerating(false);
          setStreamingMessageId(null);
        }
        return;
      }

      setComposerValue("");
      await appendUserMessageAndGenerate(content);
    },
    [
      activeSession,
      isGenerating,
      composerValue,
      composerAttachments,
      appendUserMessageAndGenerate,
      updateSession,
    ],
  );

  const handleMessageAction = useCallback(
    async (messageId: string, modifier: ResponseModifier) => {
      if (!activeSession || isGenerating) return;
      const idx = activeSession.messages.findIndex((m) => m.id === messageId);
      if (idx === -1 || activeSession.messages[idx].role !== "assistant") return;

      const modifierText: Record<ResponseModifier, string> = {
        continue: "Continue exactly where you left off. Do not restart.",
        expand: "Expand your previous answer with significantly more detail, intermediate steps, examples, common mistakes, and practical tips.",
        more_detail: "Expand your previous answer with significantly more detail, intermediate steps, examples, common mistakes, and practical tips.",
        step_by_step: "Rewrite your previous answer as a step-by-step guide.",
        examples: "Add concrete examples to your previous answer.",
        practical: "Make your previous answer more practical and actionable.",
        critique: "Critique your previous answer honestly, then provide an improved version that fixes the gaps.",
        regenerate_deeper: "Regenerate your previous answer with much greater depth, edge cases, examples, and implementation details.",
      };

      // "Regenerate deeper" should also bump depth so the pipeline runs the deep path.
      const options =
        modifier === "regenerate_deeper"
          ? { responseModifier: modifier, responseDepth: "deep_dive" as const }
          : { responseModifier: modifier };
      await appendUserMessageAndGenerate(modifierText[modifier], options);
    },
    [activeSession, isGenerating, appendUserMessageAndGenerate],
  );

  const handleWebSearch = useCallback(
    (query: string) => {
      if (!activeSession || isGenerating) return;
      setShowWebSearchModal(false);
      void appendUserMessageAndGenerate(`Web search: ${query}`, {
        webSearchMode: "on",
      });
    },
    [activeSession, isGenerating, appendUserMessageAndGenerate],
  );

  const handleDeepResearchReport = useCallback(
    (query: string, markdown: string) => {
      if (!activeSession) return;
      const userMessage: ChatMessage = {
        id: generateId(),
        role: "user",
        content: `Deep research: ${query}`,
        createdAt: new Date().toISOString(),
      };
      const assistantMessage: ChatMessage = {
        id: generateId(),
        role: "assistant",
        content: markdown,
        createdAt: new Date().toISOString(),
      };
      updateSession(activeSession.id, (s) => ({
        ...s,
        title: s.messages.filter((m) => m.role === "user").length === 0 ? titleFromMessage(query) : s.title,
        messages: [...s.messages, userMessage, assistantMessage],
      }));
    },
    [activeSession, updateSession],
  );

  const handleEditUserMessage = useCallback(
    async (messageId: string, content: string) => {
      if (!activeSession || isGenerating) return;
      const idx = activeSession.messages.findIndex((m) => m.id === messageId);
      if (idx === -1) return;

      const kept = activeSession.messages.slice(0, idx);
      const edited: ChatMessage = {
        ...activeSession.messages[idx],
        content,
        createdAt: new Date().toISOString(),
      };
      const nextMessages = [...kept, edited];

      updateSession(activeSession.id, (s) => ({
        ...s,
        messages: nextMessages,
        title: idx === 0 || s.messages.filter((m) => m.role === "user").length === 1 ? titleFromMessage(content) : s.title,
      }));

      await runGeneration(activeSession.id, nextMessages);
    },
    [activeSession, isGenerating, runGeneration, updateSession],
  );

  const handleRetryFromMessage = useCallback(
    async (messageId: string) => {
      if (!activeSession || isGenerating) return;
      const idx = activeSession.messages.findIndex((m) => m.id === messageId);
      if (idx === -1) return;
      const nextMessages = activeSession.messages.slice(0, idx + 1);
      updateSession(activeSession.id, (s) => ({ ...s, messages: nextMessages }));
      await runGeneration(activeSession.id, nextMessages);
    },
    [activeSession, isGenerating, runGeneration, updateSession],
  );

  const handlePromptSelect = useCallback(
    (prompt: string) => {
      setComposerValue(prompt);
      void handleSend(prompt);
    },
    [handleSend],
  );

  if (!hydrated || !activeSession) {
    return <div className="flex h-screen items-center justify-center bg-zinc-950 text-zinc-400">Loading…</div>;
  }

  return (
    <div className="flex h-screen overflow-hidden bg-[var(--main)] text-zinc-100">
      <ChatSidebar
        sessions={sessions}
        activeSessionId={activeSession.id}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        onSelectSession={handleSelectSession}
        onNewChat={handleNewChat}
        onRenameSession={handleRenameSession}
        onDeleteSession={handleDeleteSession}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <ChatHeader
          session={activeSession}
          onOpenSidebar={() => setSidebarOpen(true)}
          onSessionChange={(patch) => updateSession(activeSession.id, (s) => ({ ...s, ...patch }))}
        />

        <div className="flex-1 overflow-y-auto">
          <ChatMessages
            messages={activeSession.messages}
            isGenerating={isGenerating}
            streamingMessageId={streamingMessageId}
            onEditUserMessage={handleEditUserMessage}
            onRetryFromMessage={handleRetryFromMessage}
            onRegenerate3D={handleCreate3DModel}
            onRegenerateImage={handleCreateImage}
            onMessageAction={handleMessageAction}
            onPromptSelect={handlePromptSelect}
            devMode={activeSession.devMode}
            model={activeSession.model}
            provider={activeSession.provider}
          />
        </div>

        <ChatComposer
          value={composerValue}
          onChange={setComposerValue}
          onSend={() => void handleSend()}
          onStop={handleStop}
          isGenerating={isGenerating}
          session={activeSession}
          onSessionChange={(patch) => updateSession(activeSession.id, (s) => ({ ...s, ...patch }))}
          onCreate3DModel={() => setShow3DModal(true)}
          onCreateImage={() => setShowImageModal(true)}
          onAddPhotosFiles={() => setShowPhotosFilesModal(true)}
          onWebSearch={() => setShowWebSearchModal(true)}
          onDeepResearch={() => setShowDeepResearchModal(true)}
          onOpenAgent={() => setShowAgentModal(true)}
          attachments={composerAttachments}
          onRemoveAttachment={(fileId) =>
            setComposerAttachments((prev) => prev.filter((file) => file.file_id !== fileId))
          }
        />
      </div>

      <ToolPromptModal
        open={showWebSearchModal}
        title="Web Search"
        description="Search the web and synthesize a structured answer with sources when available."
        placeholder="Latest developments in local LLM inference"
        submitLabel="Search"
        onClose={() => setShowWebSearchModal(false)}
        onSubmit={handleWebSearch}
        isGenerating={isGenerating}
      />

      <AgentModeModal
        open={showAgentModal}
        onClose={() => setShowAgentModal(false)}
        permissionMode={activeSession.agentPermissionMode}
        maxSteps={activeSession.agentMaxSteps}
        conversationId={activeSession.backendConversationId}
        onResult={(goal, summary) => {
          if (!activeSession) return;
          const userMessage: ChatMessage = {
            id: generateId(),
            role: "user",
            content: `Agent task: ${goal}`,
            createdAt: new Date().toISOString(),
          };
          const assistantMessage: ChatMessage = {
            id: generateId(),
            role: "assistant",
            content: summary,
            createdAt: new Date().toISOString(),
          };
          updateSession(activeSession.id, (s) => ({
            ...s,
            messages: [...s.messages, userMessage, assistantMessage],
          }));
        }}
      />

      <DeepResearchModal
        open={showDeepResearchModal}
        onClose={() => setShowDeepResearchModal(false)}
        devMode={activeSession.devMode}
        conversationId={activeSession.backendConversationId}
        onReportReady={handleDeepResearchReport}
      />

      <CreateImageModal
        open={showImageModal}
        onClose={() => setShowImageModal(false)}
        onSubmit={handleCreateImage}
        isGenerating={isGenerating}
      />

      <Create3DModelModal
        open={show3DModal}
        onClose={() => setShow3DModal(false)}
        onSubmit={handleCreate3DModel}
        isGenerating={isGenerating}
      />

      <AddPhotosFilesModal
        open={showPhotosFilesModal}
        onClose={() => setShowPhotosFilesModal(false)}
        isBusy={isGenerating}
        onAdd={(files) =>
          setComposerAttachments((prev) => {
            const existing = new Set(prev.map((f) => f.file_id));
            const next = [...prev];
            for (const file of files) {
              if (!existing.has(file.file_id)) {
                next.push({
                  file_id: file.file_id,
                  filename: file.filename,
                  source_type: file.source_type,
                  kind: file.kind,
                  preview_url: file.preview_url,
                });
              }
            }
            return next;
          })
        }
      />
    </div>
  );
}
