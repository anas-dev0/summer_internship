import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { ChatEntry, ChatModelOption, Feedback } from "../types";
import { cleanCitations, extractSources } from "../lib/citations";
import { Logo } from "./Logo";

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
  models,
  hasDocuments,
  onFeedback,
  onSuggestion,
}: {
  entries: ChatEntry[];
  loading: boolean;
  streaming: boolean;
  activeTool: string | null;
  models: ChatModelOption[];
  hasDocuments: boolean;
  onFeedback?: (messageId: string, value: Feedback) => void;
  onSuggestion?: (text: string) => void;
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
    stickToBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
  }

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="h-7 w-7 animate-spin rounded-full border-2 border-slate-700 border-t-cyan-400" />
      </div>
    );
  }

  if (entries.length === 0) {
    return <EmptyState hasDocuments={hasDocuments} onSuggestion={onSuggestion} />;
  }

  const labelFor = (id?: string | null) =>
    id ? (models.find((m) => m.id === id)?.label ?? id.split(":").pop() ?? id) : null;

  return (
    <div ref={scrollRef} onScroll={handleScroll} className="h-full overflow-y-auto px-4 py-6 sm:px-8">
      <div className="mx-auto max-w-3xl space-y-6">
        {entries.map((entry) => (
          <MessageBubble
            key={entry.id}
            entry={entry}
            modelLabel={labelFor(entry.model)}
            onFeedback={onFeedback}
          />
        ))}
        {streaming && activeTool && <ToolIndicator name={activeTool} />}
      </div>
    </div>
  );
}

function ToolIndicator({ name }: { name: string }) {
  return (
    <div className="flex items-center gap-2 pl-11 text-xs text-cyan-300/90">
      <span className="h-3 w-3 animate-spin rounded-full border-[1.5px] border-slate-700 border-t-cyan-400" />
      {friendlyToolName(name)}
    </div>
  );
}

function MessageBubble({
  entry,
  modelLabel,
  onFeedback,
}: {
  entry: ChatEntry;
  modelLabel: string | null;
  onFeedback?: (messageId: string, value: Feedback) => void;
}) {
  if (entry.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] rounded-2xl rounded-br-md bg-gradient-to-r from-cyan-700 to-indigo-700 px-4 py-2.5 text-sm whitespace-pre-wrap text-white shadow-md">
          {entry.content}
        </div>
      </div>
    );
  }

  const sources = extractSources(entry.content);
  const done = !entry.streaming && !entry.error;

  return (
    <div className="flex gap-3">
      <div className="pt-0.5">
        <Logo size="sm" />
      </div>
      <div className="min-w-0 flex-1">
        <div
          className={`rounded-2xl rounded-tl-md px-4 py-3 ${
            entry.error ? "border border-red-900/60 bg-red-950/40" : "border border-slate-800 bg-slate-900"
          }`}
        >
          {entry.content ? (
            <div className="prose prose-sm prose-invert max-w-none prose-p:leading-relaxed prose-pre:bg-slate-950 prose-code:text-cyan-300 prose-a:text-cyan-400 prose-em:text-slate-300">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{cleanCitations(entry.content)}</ReactMarkdown>
            </div>
          ) : entry.streaming ? (
            <TypingDots />
          ) : null}
          {entry.streaming && entry.content && <span className="stream-cursor" aria-hidden />}

          {done && sources.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-800 pt-2.5">
              <span className="text-[11px] text-slate-500">Sources</span>
              {sources.map((s) => (
                <span
                  key={s}
                  className="inline-flex max-w-[16rem] items-center gap-1 truncate rounded-md border border-slate-700 bg-slate-800/70 px-2 py-0.5 text-[11px] text-slate-300"
                  title={s}
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-3 w-3 shrink-0 text-cyan-400" aria-hidden>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z" />
                  </svg>
                  <span className="truncate">{s}</span>
                </span>
              ))}
            </div>
          )}
        </div>

        {done && entry.content && (
          <MessageActions
            entry={entry}
            modelLabel={modelLabel}
            onFeedback={entry.persisted ? onFeedback : undefined}
          />
        )}
      </div>
    </div>
  );
}

function MessageActions({
  entry,
  modelLabel,
  onFeedback,
}: {
  entry: ChatEntry;
  modelLabel: string | null;
  onFeedback?: (messageId: string, value: Feedback) => void;
}) {
  const [copied, setCopied] = useState(false);
  const button = "rounded-md p-1 transition-colors hover:bg-slate-800 hover:text-slate-200";

  async function copy() {
    try {
      await navigator.clipboard.writeText(cleanCitations(entry.content).replace(/\*(.+?)\*/g, "$1"));
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable */
    }
  }

  return (
    <div className="mt-1 flex items-center gap-0.5 pl-1 text-slate-500">
      <button type="button" onClick={copy} className={button} title="Copy answer" aria-label="Copy answer">
        {copied ? <CheckIcon /> : <CopyIcon />}
      </button>
      {onFeedback && (
        <>
          <button
            type="button"
            aria-label="Helpful answer"
            aria-pressed={entry.feedback === 1}
            title="Helpful"
            onClick={() => onFeedback(entry.id, 1)}
            className={`${button} ${entry.feedback === 1 ? "text-emerald-400" : ""}`}
          >
            <ThumbIcon />
          </button>
          <button
            type="button"
            aria-label="Unhelpful answer"
            aria-pressed={entry.feedback === -1}
            title="Not helpful"
            onClick={() => onFeedback(entry.id, -1)}
            className={`${button} ${entry.feedback === -1 ? "text-red-400" : ""}`}
          >
            <ThumbIcon down />
          </button>
        </>
      )}
      {modelLabel && <span className="ml-2 text-[11px] text-slate-600">{modelLabel}</span>}
    </div>
  );
}

function TypingDots() {
  return (
    <span className="inline-flex items-center gap-1 py-1" aria-label="Generating">
      {[0, 150, 300].map((delay) => (
        <span
          key={delay}
          className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-500"
          style={{ animationDelay: `${delay}ms` }}
        />
      ))}
    </span>
  );
}

const SUGGESTIONS = [
  "Summarize the key points of my documents",
  "What are the main figures and dates mentioned?",
  "List any deadlines or obligations",
];

function EmptyState({
  hasDocuments,
  onSuggestion,
}: {
  hasDocuments: boolean;
  onSuggestion?: (text: string) => void;
}) {
  return (
    <div className="flex h-full flex-col items-center justify-center px-6 text-center">
      <Logo size="lg" />
      <h2 className="mt-4 text-lg font-semibold text-slate-100">Ask anything about your documents</h2>
      <p className="mt-1 max-w-md text-sm text-slate-500">
        Kortex searches your knowledge base with hybrid retrieval and answers with sources.
      </p>
      {hasDocuments ? (
        <div className="mt-6 flex flex-wrap justify-center gap-2">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => onSuggestion?.(s)}
              className="rounded-full border border-slate-800 bg-slate-900 px-3.5 py-1.5 text-xs text-slate-300 transition-colors hover:border-cyan-700 hover:text-cyan-200"
            >
              {s}
            </button>
          ))}
        </div>
      ) : (
        <p className="mt-6 rounded-lg border border-dashed border-slate-700 px-4 py-2.5 text-xs text-slate-400">
          Start by uploading a document in the <span className="text-slate-200">Knowledge base</span> panel.
        </p>
      )}
    </div>
  );
}

function CopyIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-3.5 w-3.5" aria-hidden>
      <rect x="9" y="9" width="11" height="11" rx="2" />
      <path d="M5 15V6a2 2 0 0 1 2-2h9" strokeLinecap="round" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" className="h-3.5 w-3.5 text-emerald-400" aria-hidden>
      <path d="m5 12 5 5 9-10" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ThumbIcon({ down }: { down?: boolean }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      className={`h-3.5 w-3.5 ${down ? "rotate-180" : ""}`}
      aria-hidden
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M7 11v9H4v-9h3Zm0 0 4-7a2 2 0 0 1 2 2v4h5.5a2 2 0 0 1 2 2.3l-1.2 6A2 2 0 0 1 17.3 20H7"
      />
    </svg>
  );
}
