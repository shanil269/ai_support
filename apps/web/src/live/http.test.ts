import { describe, expect, it, vi } from "vitest";
import { BROWSER_TIMEOUT_MS, createHttpLiveApi } from "./http";

function reply(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status });
}

describe("http live client", () => {
  it("waits longer than the server's own limits", () => {
    expect(BROWSER_TIMEOUT_MS).toBe(40_000);
    expect(BROWSER_TIMEOUT_MS).toBeGreaterThan(35_000);
  });

  it("keeps the token in memory and sends it as a bearer header", async () => {
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(reply(200, { token: "t1", expires_at: "2099-01-01T00:00:00Z" }))
      .mockResolvedValueOnce(reply(200, { answer: "a", source_ids: [], actions: [], turn: 1, signature: "s" }));
    const api = createHttpLiveApi("https://api.example.test", fetchMock);
    expect((await api.createSession("ABCDE-FGHIJ-KLMNO")).ok).toBe(true);
    const result = await api.chat("hi", "en");
    expect(result).toEqual({ ok: true, value: { answer: "a" } });
    const init = fetchMock.mock.calls[1]![1]!;
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer t1");
    expect(init.cache).toBe("no-store");
    expect(init.credentials).toBe("omit");
  });

  it("maps API errors and network failures to codes", async () => {
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(reply(429, { error: "limit_global_daily", message: "m", request_id: "r" }))
      .mockRejectedValueOnce(new DOMException("timed out", "TimeoutError"))
      .mockRejectedValueOnce(new TypeError("network"));
    const api = createHttpLiveApi("https://api.example.test", fetchMock);
    expect(await api.chat("q", "en")).toEqual({ ok: false, error: "limit_global_daily" });
    expect(await api.chat("q", "en")).toEqual({ ok: false, error: "timeout" });
    expect(await api.chat("q", "en")).toEqual({ ok: false, error: "unavailable" });
  });
});
