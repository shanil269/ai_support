// The live-mode client. Sample mode never calls it. Until the backend is deployed
// (VITE_API_ORIGIN set at build time), production builds use an offline stub that reports live AI as
// switched off without any network request. The e2e build swaps in a mock so the
// invite dialog and its error states can be tested.
import type { components } from "../api/schema";
import { createHttpLiveApi } from "./http";
import { mockLiveApi } from "./mock";

export type ErrorCode = components["schemas"]["ErrorCode"];
export type SessionCreated = components["schemas"]["SessionCreateResponse"];

export type Result<T> = { ok: true; value: T } | { ok: false; error: ErrorCode };

export interface LiveApi {
  createSession(inviteCode: string): Promise<Result<SessionCreated>>;
  chat(message: string, language: "en" | "ja"): Promise<Result<{ answer: string }>>;
  endSession(): Promise<void>;
}

const offline: LiveApi = {
  createSession: async () => ({ ok: false, error: "live_disabled" }),
  chat: async () => ({ ok: false, error: "live_disabled" }),
  endSession: async () => undefined,
};

const apiOrigin: string | undefined = import.meta.env.VITE_API_ORIGIN;

export const liveApi: LiveApi =
  import.meta.env.MODE === "e2e" ? mockLiveApi : apiOrigin ? createHttpLiveApi(apiOrigin) : offline;

/** Copy key for an API error code. */
export function errorCopyKey(code: ErrorCode): string {
  return code.startsWith("limit_") ? code : `error_${code}`;
}
