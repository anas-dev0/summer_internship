import { useState, type ReactNode } from "react";
import { useAuth } from "../context/AuthContext";
import type { Conversation, DocumentInfo } from "../types";
import { Logo } from "./Logo";
import { displayTitle } from "../lib/format";

const ACCEPTED = ".pdf,.docx,.txt,.png,.jpg,.jpeg";

function formatWhen(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  return sameDay
    ? d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString([], { month: "short", day: "numeric" });
}

export function Sidebar({
  conversations,
  selectedId,
  onSelect,
  onNewConversation,
  docs,
  onUpload,
}: {
  conversations: Conversation[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onNewConversation: () => void;
  docs: DocumentInfo[];
  onUpload: (file: File) => Promise<void>;
}) {
  const { user, logout } = useAuth();
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);

  async function upload(file: File | undefined) {
    if (!file) return;
    setUploading(true);
    setUploadError(null);
    try {
      await onUpload(file);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  const ready = docs.filter((d) => d.status === "completed").length;

  return (
    <aside className="flex w-72 shrink-0 flex-col border-r border-slate-800 bg-slate-900">
      <div className="flex items-center gap-2.5 px-4 pt-4 pb-3">
        <Logo size="sm" />
        <div className="leading-tight">
          <span className="block text-sm font-semibold text-slate-100">Kortex</span>
          <span className="block text-[11px] text-slate-500">Document Q&amp;A</span>
        </div>
      </div>

      <div className="px-3 pb-3">
        <button
          type="button"
          onClick={onNewConversation}
          className="flex w-full items-center gap-2 rounded-lg border border-slate-700 bg-slate-800/60 px-3 py-2 text-sm font-medium text-slate-100 transition-colors hover:border-slate-600 hover:bg-slate-800"
        >
          <PlusIcon />
          New chat
        </button>
      </div>

      <nav className="min-h-0 flex-1 overflow-y-auto px-3">
        <SectionTitle>Conversations</SectionTitle>
        {conversations.length === 0 && (
          <p className="px-1 py-2 text-xs text-slate-600">No conversations yet</p>
        )}
        <ul className="space-y-0.5">
          {conversations.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                onClick={() => onSelect(c.id)}
                className={`w-full rounded-md px-2.5 py-2 text-left transition-colors ${
                  c.id === selectedId
                    ? "bg-slate-800 text-white"
                    : "text-slate-400 hover:bg-slate-800/50 hover:text-slate-200"
                }`}
              >
                <span className="block truncate text-sm">{displayTitle(c.title)}</span>
                <span className="mt-0.5 block text-[11px] text-slate-600">
                  {formatWhen(c.updated_at)}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </nav>

      <section className="border-t border-slate-800 p-3">
        <div className="flex items-baseline justify-between px-1">
          <SectionTitle>Knowledge base</SectionTitle>
          <span className="text-[11px] text-slate-500">
            {ready}/{docs.length} ready
          </span>
        </div>

        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            void upload(e.dataTransfer.files?.[0]);
          }}
          className={`mt-1.5 flex cursor-pointer flex-col items-center gap-1 rounded-lg border border-dashed px-3 py-3 text-center text-xs transition-colors ${
            dragOver
              ? "border-cyan-500 bg-cyan-950/30 text-cyan-200"
              : "border-slate-700 text-slate-400 hover:border-cyan-600 hover:text-cyan-300"
          } ${uploading ? "pointer-events-none opacity-60" : ""}`}
        >
          {uploading ? (
            <span className="flex items-center gap-2">
              <Spinner /> Uploading…
            </span>
          ) : (
            <>
              <UploadIcon />
              <span>Drop a file or click to upload</span>
              <span className="text-[10px] text-slate-600">PDF, Word, text or image</span>
            </>
          )}
          <input
            type="file"
            accept={ACCEPTED}
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              void upload(file);
            }}
          />
        </label>
        {uploadError && <p className="mt-1.5 px-1 text-[11px] text-red-400">{uploadError}</p>}

        <ul className="mt-2 max-h-44 space-y-1 overflow-y-auto">
          {docs.length === 0 && (
            <li className="px-1 text-xs text-slate-600">No documents yet</li>
          )}
          {docs.map((d) => (
            <li
              key={d.id}
              className="flex items-center gap-2 rounded-md bg-slate-800/50 px-2 py-1.5"
              title={d.error ?? d.document_name}
            >
              <FileIcon />
              <span className="min-w-0 flex-1 truncate text-xs text-slate-300">
                {d.document_name}
              </span>
              <StatusBadge doc={d} />
            </li>
          ))}
        </ul>
      </section>

      <div className="flex items-center gap-2 border-t border-slate-800 px-4 py-3">
        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-600/80 text-xs font-semibold text-white">
          {(user?.full_name ?? "?").charAt(0).toUpperCase()}
        </div>
        <span className="min-w-0 flex-1 truncate text-sm text-slate-300">
          {user?.full_name}
        </span>
        <button
          type="button"
          onClick={logout}
          className="rounded-md px-2 py-1 text-xs text-slate-500 transition-colors hover:bg-slate-800 hover:text-slate-200"
        >
          Sign out
        </button>
      </div>
    </aside>
  );
}

function StatusBadge({ doc }: { doc: DocumentInfo }) {
  switch (doc.status) {
    case "completed":
      return (
        <span className="shrink-0 rounded bg-emerald-950/60 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300">
          {doc.chunk_count != null ? `${doc.chunk_count} chunks` : "Ready"}
        </span>
      );
    case "failed":
      return (
        <span className="shrink-0 rounded bg-red-950/60 px-1.5 py-0.5 text-[10px] font-medium text-red-300">
          Failed
        </span>
      );
    default:
      return (
        <span className="flex shrink-0 items-center gap-1 rounded bg-amber-950/50 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">
          <Spinner small />
          {doc.status === "pending" ? "Queued" : "Processing"}
        </span>
      );
  }
}

function SectionTitle({ children }: { children: ReactNode }) {
  return (
    <p className="px-1 pt-1 pb-1.5 text-[11px] font-semibold tracking-wider text-slate-500 uppercase">
      {children}
    </p>
  );
}

function Spinner({ small }: { small?: boolean }) {
  return (
    <span
      className={`inline-block animate-spin rounded-full border-slate-600 border-t-current ${
        small ? "h-2.5 w-2.5 border" : "h-3.5 w-3.5 border-2"
      }`}
    />
  );
}

function PlusIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4 text-slate-400" aria-hidden>
      <path d="M10 4a1 1 0 0 1 1 1v4h4a1 1 0 1 1 0 2h-4v4a1 1 0 1 1-2 0v-4H5a1 1 0 1 1 0-2h4V5a1 1 0 0 1 1-1Z" />
    </svg>
  );
}

function UploadIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5" aria-hidden>
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 16V4m0 0-4 4m4-4 4 4M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" />
    </svg>
  );
}

function FileIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-3.5 w-3.5 shrink-0 text-slate-500" aria-hidden>
      <path strokeLinecap="round" strokeLinejoin="round" d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z M14 3v5h5" />
    </svg>
  );
}
