import { apiFetch } from "./client";
import type { APIResponse, DocumentInfo, DocumentOut } from "../types";

/**
 * POST /api/v1/documents/upload — multipart form with a "file" field.
 * Content-Type is left unset so the browser adds the multipart boundary.
 */
export async function uploadDocument(file: File): Promise<DocumentOut> {
  const form = new FormData();
  form.append("file", file);

  const res = await apiFetch<APIResponse<DocumentOut>>("/api/v1/documents/upload", {
    method: "POST",
    body: form,
  });
  if (res.code !== 201 || !res.data) throw new Error(res.message);
  return res.data;
}

/** GET /api/v1/documents — the user's documents with their ingestion status. */
export function listDocuments(): Promise<DocumentInfo[]> {
  return apiFetch<DocumentInfo[]>("/api/v1/documents");
}
