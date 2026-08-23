import { useState } from "react";
import { useAuth } from "../context/AuthContext";
import { uploadDocument } from "../api/documents";
import type { Conversation } from "../types";

export interface UploadedDoc {
  name: string;
  uploadedAt: string;
  status: "uploaded" | "failed";
}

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
  onUploaded,
}: {
  conversations: Conversation[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onNewConversation: () => void;
  docs: UploadedDoc[];
  onUploaded: (doc: UploadedDoc) => void;
}) {
  const { user, logout } = useAuth();
  const [docsOpen, setDocsOpen] = useState(false);

  return (
    <aside className="flex w-72 shrink-0 flex-col border-r border-slate-800 bg-slate-900">
      <div className="flex items-center gap-2.5 px-4 pt-4 pb-3">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-cyan-500 to-indigo-600 text-sm font-bold text-white">
          R
        </div>
        <span className="text-sm font-semibold text-slate-100">RAG Chat</span>
      </div>

      <div className="px-3 pb-3">
        <button
          type="button"
          onClick={onNewConversation}
          className="w-full rounded-lg bg-slate-800 px-3 py-2 text-left text-sm font-medium text-slate-100 transition-colors hover:bg-slate-700"
        >
          + New chat
        </button>
      </div>

      <nav className="min-h-0 flex-1 overflow-y-auto px-3">
        <p className="px-1 pt-1 pb-1.5 text-[11px] font-semibold tracking-wider text-slate-500 uppercase">
          Conversations
        </p>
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
                <span className="block truncate text-sm">{c.title}</span>
                <span className="mt-0.5 block text-[11px] text-slate-600">
                  {formatWhen(c.updated_at)}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </nav>

      {/* Document uploads — the backend exposes only POST /documents/upload,
          so the list below reflects this session's uploads. */}
      <div className="border-t border-slate-800 p-3">
        <button
          type="button"
          onClick={() => setDocsOpen((o) => !o)}
          className="flex w-full items-center justify-between rounded-md px-1 py-1 text-[11px] font-semibold tracking-wider text-slate-500 uppercase hover:text-slate-300"
        >
          Knowledge base
          <span className="text-slate-500">{docsOpen ? "▾" : "▸"}</span>
        </button>

        {docsOpen && (
          <>
            <label className="mt-2 block cursor-pointer rounded-lg border border-dashed border-slate-700 px-3 py-3 text-center text-xs text-slate-400 transition-colors hover:border-cyan-600 hover:text-cyan-300">
              Upload PDF / document
              <input
                type="file"
                className="hidden"
                onChange={async (e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (!file) return;
                  try {
                    await uploadDocument(file);
                    onUploaded({ name: file.name, uploadedAt: new Date().toISOString(), status: "uploaded" });
                  } catch (err) {
                    console.error("Upload failed", err);
                    onUploaded({ name: file.name, uploadedAt: new Date().toISOString(), status: "failed" });
                  }
                }}
              />
            </label>
            <ul className="mt-2 max-h-40 space-y-1 overflow-y-auto">
              {docs.length === 0 && (
                <li className="px-1 text-xs text-slate-600">Nothing uploaded yet</li>
              )}
              {docs.map((d, i) => (
                <li
                  key={`${d.name}-${i}`}
                  className="truncate rounded-md bg-slate-800/60 px-2 py-1.5 text-xs text-slate-300"
                  title={d.name}
                >
                  <span
                    className={
                      d.status === "uploaded" ? "mr-1.5 text-emerald-400" : "mr-1.5 text-red-400"
                    }
                  >
                    ●
                  </span>
                  {d.name}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>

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
          title="Sign out"
          className="rounded-md px-2 py-1 text-xs text-slate-500 transition-colors hover:bg-slate-800 hover:text-slate-200"
        >
          Sign out
        </button>
      </div>
    </aside>
  );
}
