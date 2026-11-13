// API-01〜API-03（07-api-ipo.md）
import { apiFetch, jsonBody } from "./client";

export type SessionInfo = {
  user: { id: string; display_name: string };
  expires_at: string;
};

export function login(loginName: string, password: string): Promise<SessionInfo> {
  return apiFetch("/sessions", {
    method: "POST",
    ...jsonBody({ login_name: loginName, password }),
  });
}

export function logout(): Promise<void> {
  return apiFetch("/sessions/current", { method: "DELETE" });
}

export function currentSession(): Promise<SessionInfo> {
  return apiFetch("/sessions/current");
}
