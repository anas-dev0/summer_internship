export interface User {
  full_name: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export type MessageRole = "user" | "assistant";

export interface Message {
  id: string;
  role: MessageRole;
  content: string;
  created_at: string;
  feedback?: Feedback | null;
  model?: string | null;
}

/** User rating of an assistant answer: 1 = helpful, -1 = not helpful. */
export type Feedback = 1 | -1;

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface APIResponse<T> {
  code: number;
  message: string;
  data?: T;
}

export interface DocumentOut {
  id?: string;
  document_name: string;
  uploader: string;
  s3_path: string;
  uploaded_at: string;
  status?: string;
}

/** Ingestion status values sent by the backend ("prossessing" is its spelling). */
export type DocumentStatus = "pending" | "prossessing" | "completed" | "failed";

export interface DocumentInfo {
  id: string;
  document_name: string;
  status: DocumentStatus;
  uploaded_at: string;
  chunk_count?: number | null;
  page_count?: number | null;
  parsed_by?: string | null;
  processing_seconds?: number | null;
  error?: string | null;
}

/** A chat model the server allows (GET /models). */
export interface ChatModelOption {
  id: string;
  label: string;
  provider: string;
  default: boolean;
  available: boolean;
}

/** Events emitted by POST /conversations/{id}/messages/stream */
export type StreamEvent =
  | { type: "token"; text: string }
  | { type: "tool_start"; name: string }
  | { type: "tool_end"; name: string }
  | { type: "error"; message: string }
  | { type: "done"; message_id: string | null; model?: string | null };

/** A chat bubble shown in the UI (may not exist server-side while streaming) */
export interface ChatEntry {
  id: string;
  role: MessageRole;
  content: string;
  streaming?: boolean;
  error?: boolean;
  /** true once the message exists server-side (id is the real message id) */
  persisted?: boolean;
  feedback?: Feedback | null;
  model?: string | null;
}
