import { apiFetch } from "./client";
import type { ChatModelOption } from "../types";

/** GET /api/v1/models — chat models enabled on the server. */
export function listModels(): Promise<ChatModelOption[]> {
  return apiFetch<ChatModelOption[]>("/api/v1/models");
}
