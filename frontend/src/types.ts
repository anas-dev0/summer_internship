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
}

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
  document_name: string;
  uploader: string;
  s3_path: string;
  uploaded_at: string;
}

/** Events emitted by POST /conversations/{id}/messages/stream */
export type StreamEvent =
  | { type: "token"; text: string }
  | { type: "tool_start"; name: string }
  | { type: "tool_end"; name: string }
  | { type: "error"; message: string }
  | { type: "done"; message_id: string | null };

/** A chat bubble shown in the UI (may not exist server-side while streaming) */
export interface ChatEntry {
  id: string;
  role: MessageRole;
  content: string;
  streaming?: boolean;
  error?: boolean;
}
