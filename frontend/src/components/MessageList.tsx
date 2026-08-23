import { useEffect, useRef } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { ChatEntry } from "../types";

function friendlyToolName(name: string): string {
  if (name.includes("search")) return "Searching your documents…";
  if (name) return `Running ${name}…`;
  return "Thinking…";
}

export function MessageList({
  entries,
  loading,
  streaming,
  activeTool,
  hasSelection,
}: {
  entries: ChatEntry[];
  loading: boolean;
  streaming: boolean;
  activeTool: string | null;
  hasSelection: boolean;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottomRef = useRef(true);

  // Auto-scroll while streaming unless the user scrolled up to read.
  useEffect(() => {
    const el = scrollRef.current;
    if (el && stickToBottomRef.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [entries, activeTool]);

  function handleScroll() {
    const el = scrollRef.current;
    if (!el) return;
    stickToBottomRef.current =
      el.scrollHeight - el.scrollTop - el.clientHeight < 120;
  }

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="h-7 w-7 animate-spin rounded-full border-2 border-slate-700 border-t-cyan-400" />
      </div>
    );
  }

  if (entries.length === 0) {
    return <EmptyState hasSelection={hasSelection} />;
  }

  return (
    <div
      ref={scrollRef}
      onScroll={handleScroll}
      className="h-full overflow-y-auto px-4 py-6 sm:px-8"
    >
      <div className="mx-auto max-w-3xl space-y-5">
        {entries.map((entry) => (
          <MessageBubble key={entry.id} entry={entry} />
        ))}
        {streaming && activeTool && <ToolIndicator name={activeTool} />}
      </div>
    </div>
  );
}

function ToolIndicator({ name }: { name: string }) {
  return (
    <div className="flex items-center gap-2 text-xs text-cyan-300/90">
      <span className="h-3 w-3 animate-spin rounded-full border-[1.5px] border-slate-700 border-t-cyan-400" />
      {friendlyToolName(name)}
    </div>
  );
}

function MessageBubble({ entry }: { entry: ChatEntry }) {
  const isUser = entry.role === "user";

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] rounded-2xl rounded-br-md bg-gradient-to-r from-cyan-700 to-indigo-700 px-4 py-2.5 text-sm whitespace-pre-wrap text-white shadow-md">
          {entry.content}
        </div>
      </div>
    );
  }

  const showCursor = entry.streaming;

  return (
    <div className="flex justify-start">
      <div
        className={`max-w-[85%] rounded-2xl rounded-bl-md px-4 py-3 shadow-md ${
          entry.error
            ? "border border-red-900/60 bg-red-950/40"
            : "border border-slate-800 bg-slate-900"
        }`}
      >
        {entry.content ? (
          <div className="prose prose-sm prose-invert max-w-none prose-pre:bg-slate-950 prose-code:text-cyan-300 prose-a:text-cyan-400">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {entry.content}
            </ReactMarkdown>
          </div>
        ) : showCursor ? (
          <span className="text-sm text-slate-500">…</span>
        ) : null}
        {showCursor && entry.content && <span className="stream-cursor" aria-hidden />}
      </div>
    </div>
  );
}

const SUGGESTIONS = [
  "Summarize the key points of my documents",
  "What are the main findings mentioned?",
  "List any dates or deadlines referenced",
];

function EmptyState({ hasSelection }: { hasSelection: boolean }) {
  return (
    <div className="flex h-full flex-col items-center justify-center px-6 text-center">
      <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-500 to-indigo-600 text-2xl font-bold text-white shadow-lg shadow-cyan-500/20">
        R
      </div>
      <h2 className="text-lg font-semibold text-slate-200">
        Ask anything about your documents
      </h2>
      <p className="mt-1 max-w-md text-sm text-slate-500">
        The assistant searches your knowledge base and cites sources. Upload files
        from the sidebar, then start chatting.
      </p>
      {hasSelection && (
        <div className="mt-6 flex flex-wrap justify-center gap-2">
          {SUGGESTIONS.map((s) => (
            <span
              key={s}
              className="rounded-full border border-slate-800 bg-slate-900 px-3.5 py-1.5 text-xs text-slate-400"
            >
              {s}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
