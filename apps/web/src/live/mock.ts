// Test double for the e2e build only. Vite removes it from production bundles
// because it is reached only when MODE === "e2e"; scripts/check-bundle.mjs checks.
import type { ErrorCode, LiveApi } from "./api";

const MOCK_ERRORS: Record<string, ErrorCode> = {
  "MOCK-EXPIRED-01": "invite_expired",
  "MOCK-REVOKED-01": "invite_revoked",
  "MOCK-ATTEMPTS-1": "invite_attempts",
  "MOCK-DISABLED-1": "live_disabled",
};

export const mockLiveApi: LiveApi = {
  async createSession(code) {
    const normalized = code.trim().toUpperCase();
    if (normalized === "MOCK-VALID-0001") {
      return { ok: true, value: { token: "mock-token", expires_at: "2099-01-01T00:00:00Z" } };
    }
    return { ok: false, error: MOCK_ERRORS[normalized] ?? "invite_invalid" };
  },
  async chat() {
    return { ok: true, value: { answer: "Mock live answer." } };
  },
  async endSession() {},
};
