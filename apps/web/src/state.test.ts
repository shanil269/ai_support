import { describe, expect, it } from "vitest";
import { lookupOrder, passage, scenarios, t, LANGUAGES } from "./content";
import { citedSources, demoTicketId, initialState, inputError, reduce, scenarioDone, type State } from "./state";

function run(state: State, ...events: Parameters<typeof reduce>[1][]): State {
  return events.reduce(reduce, state);
}

describe.each(LANGUAGES)("sample scenarios (%s)", (lang) => {
  it("every cited source exists and matches the language", () => {
    for (const scenario of scenarios(lang)) {
      for (const step of scenario.steps) {
        if (step.role !== "assistant") continue;
        for (const id of step.source_ids) expect(passage(id)?.language).toBe(lang);
      }
    }
  });

  it("damaged item: order lookup, edit, confirm", () => {
    let s = run(initialState(lang), { type: "start_scenario", scenarioId: "damaged-item" }, { type: "advance" });
    expect(s.awaitingOrder).toBe(true);
    s = reduce(s, { type: "lookup_order", orderId: "YZ-24005", code: "0000" });
    expect(s.orderError).toBe(true);
    s = run(s, { type: "lookup_order", orderId: "yz-24005", code: "6612" }, { type: "advance" });
    expect(s.order?.order_id).toBe("YZ-24005");
    expect(s.ticket?.orderId).toBe("YZ-24005");
    s = run(s, { type: "edit_ticket", summary: "Edited summary." }, { type: "confirm_ticket", receiptId: "DEMO-TEST" });
    expect(s.receiptId).toBe("DEMO-TEST");
    expect(s.ticket).toBeNull();
    expect(scenarioDone(s)).toBe(true);
    expect(citedSources(s)).toEqual([`pol-damage-${lang}`]);
  });

  it("confirm is refused for an empty summary", () => {
    let s = run(initialState(lang), { type: "start_scenario", scenarioId: "damaged-item" }, { type: "advance" },
      { type: "lookup_order", orderId: "YZ-24005", code: "6612" }, { type: "advance" }, { type: "edit_ticket", summary: "  " });
    s = reduce(s, { type: "confirm_ticket", receiptId: "DEMO-X" });
    expect(s.receiptId).toBeNull();
  });

  it("policy question finishes after one answer", () => {
    const s = run(initialState(lang), { type: "start_scenario", scenarioId: "policy-question" }, { type: "advance" });
    expect(scenarioDone(s)).toBe(true);
    expect(citedSources(s).length).toBeGreaterThan(0);
  });

  it("order status: a different valid order shows details but does not advance", () => {
    let s = run(initialState(lang), { type: "start_scenario", scenarioId: "order-status" }, { type: "advance" });
    s = reduce(s, { type: "lookup_order", orderId: "YZ-24001", code: "4821" });
    expect(s.order?.order_id).toBe("YZ-24001");
    expect(s.typing).toBe(false);
    s = run(s, { type: "lookup_order", orderId: "YZ-24002", code: "7360" }, { type: "advance" });
    expect(scenarioDone(s)).toBe(true);
  });
});

describe("state", () => {
  it("changing language starts a new chat with a notice", () => {
    const s = run(initialState("en"), { type: "start_scenario", scenarioId: "policy-question" }, { type: "set_language", lang: "ja" });
    expect(s.lang).toBe("ja");
    expect(s.messages).toEqual([]);
    expect(s.notice).toBe("language_change_notice");
  });

  it("reset clears everything and returns to sample mode", () => {
    const s = run(initialState("en"), { type: "live_started" }, { type: "live_question", text: "hi" }, { type: "reset" });
    expect(s.mode).toBe("sample");
    expect(s.messages).toEqual([]);
  });

  it("input limits", () => {
    expect(inputError(" ")).toBe("error_input_empty");
    expect(inputError("あ".repeat(800))).toBeNull();
    expect(inputError("あ".repeat(801))).toBe("error_input_too_long");
  });

  it("order lookup needs both fields", () => {
    expect(lookupOrder("YZ-24002", "7360")?.order_id).toBe("YZ-24002");
    expect(lookupOrder("YZ-24002", "4821")).toBeUndefined();
    expect(lookupOrder("YZ-99999", "7360")).toBeUndefined();
  });

  it("unknown source IDs are rejected", () => {
    expect(passage("pol-made-up-en")).toBeUndefined();
  });

  it("copy placeholders are filled", () => {
    expect(t("en", "sources_button", { count: 2 })).toBe("Sources (2)");
  });

  it("demo ticket IDs have the expected shape", () => {
    expect(demoTicketId()).toMatch(/^DEMO-[A-Z2-9]{4}$/);
  });
});
