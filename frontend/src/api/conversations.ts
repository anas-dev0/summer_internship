import { apiFetch, ApiError, getToken } from "./client";
import type { Conversation, Feedback, Message, StreamEvent } from "../types";

export function listConversations(): Promise<Conversation[]> {
  return apiFetch<Conversation[]>("/api/v1/conversations");
}

export function createConversation(title?: string): Promise<Conversation> {
  return apiFetch<Conversation>("/api/v1/conversations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
}

export function getMessages(conversationId: string): Promise<Message[]> {
  return apiFetch<Message[]>(`/api/v1/conversations/${conversationId}/messages`);
}

export function sendFeedback(
  conversationId: string,
  messageId: string,
  value: Feedback,
): Promise<Message> {
  return apiFetch<Message>(
    `/api/v1/conversations/${conversationId}/messages/${messageId}/feedback`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ value }),
    },
  );
}

/**
 * POST /api/v1/conversations/{id}/messages/stream — Server-Sent Events.
 *
 * Native EventSource can't be used because the endpoint is POST with a JSON
 * body, so we read the response body manually and parse the SSE wire format
 * (event/data lines separated by blank lines).
 *
 * Yields typed StreamEvents; the generator finishes once the server closes
 * the stream after its terminal "done" event.
 */
export async function* streamMessage(
  conversationId: string,
  content: string,
  model: string | null,
  signal?: AbortSignal,
): AsyncGenerator<StreamEvent> {
  const headers = new Headers({
    "Content-Type": "application/json",
    Accept: "text/event-stream",
  });
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let res: Response;
  try {
    res = await fetch(`/api/v1/conversations/${conversationId}/messages/stream`, {
      method: "POST",
      headers,
      body: JSON.stringify(model ? { content, model } : { content }),
      signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(0, "Cannot reach the server. Is the API running on port 8000?");
  }

  if (!res.ok || !res.body) {
    const detail = res.body ? await res.text() : res.statusText;
    throw new ApiError(res.status, detail || "Failed to open stream");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const flush = (): StreamEvent[] => {
    const events: StreamEvent[] = [];
    for (;;) {
      const m = /\r\n\r\n|\n\n/.exec(buffer);
      if (!m) break;
      const raw = buffer.slice(0, m.index);
      buffer = buffer.slice(m.index + m[0].length);
      const evt = parseSSEBlock(raw);
      if (evt) events.push(evt);
    }
    return events;
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    yield* flush();
  }

  // Flush the decoder and dispatch any final unterminated event.
  buffer += decoder.decode();
  yield* flush();
  if (buffer.trim()) {
    const evt = parseSSEBlock(buffer);
    if (evt) yield evt;
  }
}

function parseSSEBlock(raw: string): StreamEvent | null {
  let eventName = "message";
  const dataLines: string[] = [];

  for (const line of raw.split(/\r?\n/)) {
    if (!line || line.startsWith(":")) continue;
    if (line.startsWith("event:")) {
      eventName = line.slice("event:".length).trim();
    } else if (line.startsWith("data:")) {
      // strip exactly one leading space per the SSE spec
      dataLines.push(line.slice("data:".length).replace(/^ /, ""));
    }
  }
  if (dataLines.length === 0) return null;

  let payload: Record<string, unknown>;
  try {
    payload = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
  } catch {
    return null;
  }

  switch (eventName) {
    case "token":
      return { type: "token", text: String(payload.text ?? "") };
    case "tool_start":
      return { type: "tool_start", name: String(payload.name ?? "") };
    case "tool_end":
      return { type: "tool_end", name: String(payload.name ?? "") };
    case "error":
      return { type: "error", message: String(payload.message ?? "Generation failed") };
    case "done":
      return {
        type: "done",
        message_id: (payload.message_id as string) ?? null,
        model: (payload.model as string) ?? null,
      };
    default:
      // fall back to the embedded type field if the server adds events later
      return typeof payload.type === "string" ? (payload as unknown as StreamEvent) : null;
  }
}
