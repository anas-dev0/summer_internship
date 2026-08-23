import { apiFetch } from "./client";
import type { APIResponse, TokenResponse, User } from "../types";

/**
 * POST /api/v1/auth/token — OAuth2PasswordRequestForm, so the payload must be
 * form-encoded with the email in the "username" field.
 */
export async function login(email: string, password: string): Promise<TokenResponse> {
  const body = new URLSearchParams({ username: email, password });
  return apiFetch("/api/v1/auth/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
}

/** POST /api/v1/auth/register — success/failure is signalled via body.code. */
export async function register(
  fullName: string,
  email: string,
  password: string,
): Promise<APIResponse<unknown>> {
  const res = await apiFetch<APIResponse<unknown>>("/api/v1/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ full_name: fullName, email, password }),
  });
  if (res.code !== 201) throw new Error(res.message);
  return res;
}

/** GET /api/v1/auth/users/me/ */
export async function getMe(): Promise<User> {
  return apiFetch<User>("/api/v1/auth/users/me/");
}
