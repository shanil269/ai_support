// HTTP client for the live API. Used only when the build sets VITE_API_ORIGIN; sample
// mode never calls it. The browser gives up after 40 seconds, after the server's own
// limits (15 s per provider call, 35 s per Lambda run), so the server's error arrives
// first. Errors are never cached or shown as answers.
import type { components } from "../api/schema";
import type { ErrorCode, LiveApi, Result } from "./api";

export const BROWSER_TIMEOUT_MS = 40_000;

type ChatResponse = components["schemas"]["ChatResponse"];

export function createHttpLiveApi(origin: string, fetchImpl: typeof fetch = fetch): LiveApi {
  let token: string | null = null; // memory only: never storage, URLs, or logs

  async function call<T>(method: string, path: string, body?: unknown): Promise<Result<T>> {
    try {
      const response = await fetchImpl(`${origin}${path}`, {
        method,
        cache: "no-store",
        credentials: "omit",
        referrerPolicy: "no-referrer",
        signal: AbortSignal.timeout(BROWSER_TIMEOUT_MS),
        headers: {
          ...(body === undefined ? {} : { "Content-Type": "application/json" }),
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      if (response.status === 204) return { ok: true, value: undefined as T };
      const data = (await response.json()) as T | { error: ErrorCode };
      if (!response.ok) {
        const error = (data as { error?: ErrorCode }).error ?? "unavailable";
        if (error === "session_ended" || error === "invite_revoked" || error === "invite_expired") token = null;
        return { ok: false, error };
      }
      return { ok: true, value: data as T };
    } catch (error) {
      const timedOut = error instanceof DOMException && error.name === "TimeoutError";
      return { ok: false, error: timedOut ? "timeout" : "unavailable" };
    }
  }

  return {
    async createSession(inviteCode) {
      const result = await call<components["schemas"]["SessionCreateResponse"]>("POST", "/sessions", { invite_code: inviteCode });
      if (result.ok) token = result.value.token;
      return result;
    },
    async chat(message, language) {
      const result = await call<ChatResponse>("POST", "/chat", { language, message, history: [] });
      return result.ok ? { ok: true, value: { answer: result.value.answer } } : result;
    },
    async endSession() {
      if (token) await call<void>("DELETE", "/sessions/current");
      token = null;
    },
  };
}
