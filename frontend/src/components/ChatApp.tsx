import { useCallback, useEffect, useRef, useState } from "react";
import * as conversationsApi from "../api/conversations";
import type { ChatEntry, Conversation } from "../types";
import { Sidebar, type UploadedDoc } from "./Sidebar";
import { MessageList } from "./MessageList";
import { Composer } from "./Composer";

export function ChatApp() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [activeTool, setActiveTool] = useState<string | null>(null);
  const [docs, setDocs] = useState<UploadedDoc[]>([]);
  const abortRef = useRef<AbortController | null>(null);

  // The backend has no document-list endpoint, so uploads are tracked
  // client-side for the current session only.
  const addDoc = useCallback((doc: UploadedDoc) => {
    setDocs((prev) => [doc, ...prev]);
  }, []);

  const refreshConversations = useCallback(async () => {
    try {
      setConversations(await conversationsApi.listConversations());
    } catch {
      /* handled globally by AuthContext on 401 */
    }
  }, []);

  useEffect(() => {
    void refreshConversations();
  }, [refreshConversations]);

  const selectConversation = useCallback(async (id: string) => {
    if (streaming) return;
    setSelectedId(id);
    setLoadingMessages(true);
    setEntries([]);
    try {
      const messages = await conversationsApi.getMessages(id);
      setEntries(
        messages.map((m) => ({ id: m.id, role: m.role, content: m.content })),
      );
    } catch (err) {
      setEntries([
        {
          id: "load-error",
          role: "assistant",
          content:
            err instanceof Error ? err.message : "Could not load this conversation.",
          error: true,
        },
      ]);
    } finally {
      setLoadingMessages(false);
    }
  }, [streaming]);

  async function handleNewConversation() {
    if (streaming) return;
    try {
      const conv = await conversationsApi.createConversation();
      setConversations((prev) => [conv, ...prev]);
      setSelectedId(conv.id);
      setEntries([]);
    } catch (err) {
      console.error("Failed to create conversation", err);
    }
  }

  async function handleSend(content: string) {
    let convId = selectedId;

    // Lazily create a conversation on first message if none is selected.
    if (!convId) {
      try {
        const conv = await conversationsApi.createConversation();
        convId = conv.id;
        setConversations((prev) => [conv, ...prev]);
        setSelectedId(conv.id);
      } catch (err) {
        console.error("Failed to create conversation", err);
        return;
      }
    }

    const assistantId = `assistant-${Date.now()}`;
    setEntries((prev) => [
      ...prev,
      { id: `user-${Date.now()}`, role: "user", content },
      { id: assistantId, role: "assistant", content: "", streaming: true },
    ]);
    setStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      for await (const event of conversationsApi.streamMessage(
        convId,
        content,
        controller.signal,
      )) {
        switch (event.type) {
          case "token":
            setEntries((prev) =>
              prev.map((e) =>
                e.id === assistantId ? { ...e, content: e.content + event.text } : e,
              ),
            );
            break;
          case "tool_start":
            setActiveTool(event.name);
            break;
          case "tool_end":
            setActiveTool(null);
            break;
          case "error":
            setEntries((prev) =>
              prev.map((e) =>
                e.id === assistantId
                  ? { ...e, content: event.message, error: true, streaming: false }
                  : e,
              ),
            );
            break;
          case "done":
            setEntries((prev) =>
              prev.map((e) =>
                e.id === assistantId
                  ? { ...e, id: event.message_id ?? e.id, streaming: false }
                  : e,
              ),
            );
            break;
        }
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setEntries((prev) =>
          prev.map((e) =>
            e.id === assistantId && !e.content
              ? {
                  ...e,
                  content:
                    err instanceof Error
                      ? err.message
                      : "Connection lost while streaming.",
                  error: true,
                  streaming: false,
                }
              : e,
          ),
        );
      }
    } finally {
      abortRef.current = null;
      setActiveTool(null);
      setStreaming(false);
      // Keep sidebar ordering/timestamps fresh.
      void refreshConversations();
    }
  }

  function stopStreaming() {
    abortRef.current?.abort();
  }

  return (
    <div className="flex h-full">
      <Sidebar
        conversations={conversations}
        selectedId={selectedId}
        onSelect={selectConversation}
        onNewConversation={handleNewConversation}
        docs={docs}
        onUploaded={addDoc}
      />

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-slate-800 bg-slate-900/60 px-5 backdrop-blur">
          <h2 className="truncate text-sm font-medium text-slate-200">
            {conversations.find((c) => c.id === selectedId)?.title ?? "New chat"}
          </h2>
          <span className="ml-auto rounded-full border border-cyan-800/60 bg-cyan-950/40 px-2.5 py-0.5 text-[11px] font-medium text-cyan-300">
            Hybrid RAG
          </span>
        </header>

        <div className="min-h-0 flex-1">
          <MessageList
            entries={entries}
            loading={loadingMessages}
            streaming={streaming}
            activeTool={activeTool}
            hasSelection={!!selectedId || entries.length > 0}
          />
        </div>

        <Composer
          disabled={streaming}
          onSend={handleSend}
          onStop={stopStreaming}
        />
      </main>
    </div>
  );
}
