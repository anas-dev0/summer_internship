import { useCallback, useEffect, useRef, useState } from "react";
import * as conversationsApi from "../api/conversations";
import { listDocuments, uploadDocument } from "../api/documents";
import { listModels } from "../api/models";
import type { ChatEntry, ChatModelOption, Conversation, DocumentInfo, Feedback } from "../types";
import { Sidebar } from "./Sidebar";
import { displayTitle } from "../lib/format";
import { MessageList } from "./MessageList";
import { Composer } from "./Composer";
import { ModelPicker } from "./ModelPicker";

const MODEL_KEY = "kortex_model";
const DOC_POLL_MS = 3000;

function readStoredModel(): string | null {
  try {
    return localStorage.getItem(MODEL_KEY);
  } catch {
    return null;
  }
}

export function ChatApp() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [activeTool, setActiveTool] = useState<string | null>(null);
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [models, setModels] = useState<ChatModelOption[]>([]);
  const [model, setModel] = useState<string | null>(readStoredModel);
  const abortRef = useRef<AbortController | null>(null);

  const refreshConversations = useCallback(async () => {
    try {
      setConversations(await conversationsApi.listConversations());
    } catch {
      /* handled globally by AuthContext on 401 */
    }
  }, []);

  const refreshDocs = useCallback(async () => {
    try {
      setDocs(await listDocuments());
    } catch {
      /* keep the last known list */
    }
  }, []);

  useEffect(() => {
    void refreshConversations();
    void refreshDocs();
    listModels()
      .then((list) => {
        setModels(list);
        // Fall back to the server default if the stored choice is gone or unusable.
        setModel((current) => {
          const ok = list.find((m) => m.id === current && m.available);
          return ok ? ok.id : (list.find((m) => m.default)?.id ?? null);
        });
      })
      .catch(() => setModels([]));
  }, [refreshConversations, refreshDocs]);

  // Poll while documents are being ingested so their status updates live.
  const ingesting = docs.some((d) => d.status === "pending" || d.status === "prossessing");
  useEffect(() => {
    if (!ingesting) return;
    const timer = setInterval(() => void refreshDocs(), DOC_POLL_MS);
    return () => clearInterval(timer);
  }, [ingesting, refreshDocs]);

  function chooseModel(id: string) {
    setModel(id);
    try {
      localStorage.setItem(MODEL_KEY, id);
    } catch {
      /* storage unavailable */
    }
  }

  async function handleUpload(file: File) {
    await uploadDocument(file);
    await refreshDocs();
  }

  const selectConversation = useCallback(
    async (id: string) => {
      if (streaming) return;
      setSelectedId(id);
      setLoadingMessages(true);
      setEntries([]);
      try {
        const messages = await conversationsApi.getMessages(id);
        setEntries(
          messages.map((m) => ({
            id: m.id,
            role: m.role,
            content: m.content,
            persisted: true,
            feedback: m.feedback ?? null,
            model: m.model ?? null,
          })),
        );
      } catch (err) {
        setEntries([
          {
            id: "load-error",
            role: "assistant",
            content: err instanceof Error ? err.message : "Could not load this conversation.",
            error: true,
          },
        ]);
      } finally {
        setLoadingMessages(false);
      }
    },
    [streaming],
  );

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
    if (streaming) return;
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
      { id: assistantId, role: "assistant", content: "", streaming: true, model },
    ]);
    setStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    const update = (fn: (e: ChatEntry) => ChatEntry) =>
      setEntries((prev) => prev.map((e) => (e.id === assistantId ? fn(e) : e)));

    try {
      for await (const event of conversationsApi.streamMessage(convId, content, model, controller.signal)) {
        switch (event.type) {
          case "token":
            update((e) => ({ ...e, content: e.content + event.text }));
            break;
          case "tool_start":
            setActiveTool(event.name);
            break;
          case "tool_end":
            setActiveTool(null);
            break;
          case "error":
            update((e) => ({ ...e, content: event.message, error: true, streaming: false }));
            break;
          case "done":
            update((e) => ({
              ...e,
              id: event.message_id ?? e.id,
              streaming: false,
              persisted: !!event.message_id,
              model: event.model ?? e.model,
            }));
            break;
        }
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        update((e) =>
          e.content
            ? e
            : {
                ...e,
                content: err instanceof Error ? err.message : "Connection lost while streaming.",
                error: true,
                streaming: false,
              },
        );
      }
    } finally {
      abortRef.current = null;
      setActiveTool(null);
      setStreaming(false);
      update((e) => (e.streaming ? { ...e, streaming: false } : e));
      // Keep sidebar ordering/titles fresh.
      void refreshConversations();
    }
  }

  async function handleFeedback(messageId: string, value: Feedback) {
    if (!selectedId) return;
    const setFeedback = (feedback: Feedback | null) =>
      setEntries((prev) => prev.map((e) => (e.id === messageId ? { ...e, feedback } : e)));
    const previous = entries.find((e) => e.id === messageId)?.feedback ?? null;
    setFeedback(value); // optimistic
    try {
      await conversationsApi.sendFeedback(selectedId, messageId, value);
    } catch {
      setFeedback(previous);
    }
  }

  const title = displayTitle(conversations.find((c) => c.id === selectedId)?.title ?? "");

  return (
    <div className="flex h-full">
      <Sidebar
        conversations={conversations}
        selectedId={selectedId}
        onSelect={selectConversation}
        onNewConversation={handleNewConversation}
        docs={docs}
        onUpload={handleUpload}
      />

      <main className="flex min-w-0 flex-1 flex-col bg-slate-950">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-slate-800 bg-slate-900/60 px-5 backdrop-blur">
          <h2 className="min-w-0 truncate text-sm font-medium text-slate-200">{title}</h2>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden rounded-full border border-cyan-900/60 bg-cyan-950/30 px-2.5 py-1 text-[11px] font-medium text-cyan-300 sm:inline">
              Hybrid RAG
            </span>
            <ModelPicker models={models} value={model} onChange={chooseModel} disabled={streaming} />
          </div>
        </header>

        <div className="min-h-0 flex-1">
          <MessageList
            entries={entries}
            loading={loadingMessages}
            streaming={streaming}
            activeTool={activeTool}
            models={models}
            hasDocuments={docs.some((d) => d.status === "completed")}
            onFeedback={handleFeedback}
            onSuggestion={handleSend}
          />
        </div>

        <Composer disabled={streaming} onSend={handleSend} onStop={() => abortRef.current?.abort()} />
      </main>
    </div>
  );
}
