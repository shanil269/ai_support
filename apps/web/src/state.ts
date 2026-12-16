// Conversation state for sample and live mode. Pure functions, unit-tested.
import { lookupOrder, scenarios, type Language, type Order, type SampleAction, type Scenario } from "./content";

export type Message =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "assistant"; text: string; sourceIds: string[] }
  | { id: number; role: "notice"; copyKey: string };

export interface TicketDraft {
  orderId: string;
  topic: string;
  summary: string;
}

export interface State {
  lang: Language;
  mode: "sample" | "live";
  scenarioId: string | null;
  /** Index of the next scenario step to play. */
  step: number;
  messages: Message[];
  typing: boolean;
  awaitingOrder: boolean;
  order: Order | null;
  orderError: boolean;
  ticket: TicketDraft | null;
  receiptId: string | null;
  /** A notice shown in the status line (language change, reset). */
  notice: string | null;
  nextId: number;
}

export function initialState(lang: Language): State {
  return {
    lang,
    mode: "sample",
    scenarioId: null,
    step: 0,
    messages: [],
    typing: false,
    awaitingOrder: false,
    order: null,
    orderError: false,
    ticket: null,
    receiptId: null,
    notice: null,
    nextId: 1,
  };
}

export type Event =
  | { type: "start_scenario"; scenarioId: string }
  | { type: "advance" }
  | { type: "lookup_order"; orderId: string; code: string }
  | { type: "edit_ticket"; summary: string }
  | { type: "cancel_ticket" }
  | { type: "confirm_ticket"; receiptId: string }
  | { type: "set_language"; lang: Language }
  | { type: "reset" }
  | { type: "live_started" }
  | { type: "live_question"; text: string }
  | { type: "live_answer"; text: string }
  | { type: "live_error"; copyKey: string };

export function currentScenario(state: State): Scenario | undefined {
  return scenarios(state.lang).find((s) => s.scenario_id === state.scenarioId);
}

/** All source IDs cited so far, newest answer first, without duplicates. */
export function citedSources(state: State): string[] {
  const seen = new Set<string>();
  for (const message of [...state.messages].reverse()) {
    if (message.role === "assistant") message.sourceIds.forEach((id) => seen.add(id));
  }
  return [...seen];
}

export function scenarioDone(state: State): boolean {
  const scenario = currentScenario(state);
  return !!scenario && state.step >= scenario.steps.length && !state.typing;
}

/** The order the scenario expects next, from the next assistant step's order_lookup action. */
export function expectedOrder(state: State): { order_id: string; verification_code: string } | null {
  const scenario = currentScenario(state);
  if (!scenario || !state.awaitingOrder) return null;
  for (const step of scenario.steps.slice(state.step)) {
    if (step.role === "assistant") {
      const lookup = step.actions.find((a): a is Extract<SampleAction, { type: "order_lookup" }> => a.type === "order_lookup");
      if (lookup) return { order_id: lookup.order_id, verification_code: lookup.verification_code };
    }
  }
  return null;
}

type NewMessage = Message extends infer M ? (M extends Message ? Omit<M, "id"> : never) : never;

function push(state: State, message: NewMessage): State {
  return { ...state, messages: [...state.messages, { ...message, id: state.nextId } as Message], nextId: state.nextId + 1 };
}

/** Plays the next step. A user step is followed by "typing" until the assistant step plays. */
function playNext(state: State): State {
  const scenario = currentScenario(state);
  const step = scenario?.steps[state.step];
  if (!scenario || !step) return { ...state, typing: false };
  let next: State = { ...state, step: state.step + 1 };
  if (step.role === "user" && "text" in step) {
    next = push(next, { role: "user", text: step.text });
    return { ...next, typing: true };
  }
  if (step.role === "assistant") {
    next = push(next, { role: "assistant", text: step.text, sourceIds: step.source_ids });
    next = { ...next, typing: false };
    for (const action of step.actions) {
      if (action.type === "request_order_details") next = { ...next, awaitingOrder: true };
      if (action.type === "order_lookup") next = { ...next, awaitingOrder: false };
      if (action.type === "ticket_draft") {
        next = { ...next, ticket: { orderId: action.order_id, topic: scenario.title, summary: action.summary } };
      }
    }
    return next;
  }
  return { ...next, typing: false };
}

export function reduce(state: State, event: Event): State {
  switch (event.type) {
    case "start_scenario": {
      const fresh = { ...initialState(state.lang), nextId: state.nextId, scenarioId: event.scenarioId };
      return playNext(fresh);
    }
    case "advance":
      return state.typing ? playNext(state) : state;
    case "lookup_order": {
      const order = lookupOrder(event.orderId, event.code) ?? null;
      if (!order) return { ...state, order: null, orderError: true };
      let next: State = { ...state, order, orderError: false };
      const expected = expectedOrder(state);
      if (expected && expected.order_id === order.order_id) {
        const scenario = currentScenario(state);
        const step = scenario?.steps[state.step];
        if (step && step.role === "user" && "text" in step) next = playNext(next);
      }
      return next;
    }
    case "edit_ticket":
      return state.ticket ? { ...state, ticket: { ...state.ticket, summary: event.summary } } : state;
    case "cancel_ticket":
      return { ...state, ticket: null };
    case "confirm_ticket": {
      if (!state.ticket || !state.ticket.summary.trim()) return state;
      let next: State = { ...state, ticket: null, receiptId: event.receiptId };
      const scenario = currentScenario(state);
      const step = scenario?.steps[state.step];
      if (step && step.role === "user" && "event" in step) next = { ...next, step: next.step + 1 };
      const after = scenario?.steps[next.step];
      if (after && after.role === "system") next = { ...next, step: next.step + 1 };
      return next;
    }
    case "set_language":
      return { ...initialState(event.lang), nextId: state.nextId, notice: "language_change_notice" };
    case "reset":
      return { ...initialState(state.lang), nextId: state.nextId, notice: "reset_notice" };
    case "live_started":
      return { ...initialState(state.lang), nextId: state.nextId, mode: "live", notice: "mode_live_badge" };
    case "live_question":
      return { ...push(state, { role: "user", text: event.text }), typing: true, notice: null };
    case "live_answer":
      return { ...push(state, { role: "assistant", text: event.text, sourceIds: [] }), typing: false };
    case "live_error":
      return { ...push(state, { role: "notice", copyKey: event.copyKey }), typing: false };
  }
}

export const MAX_MESSAGE_CHARS = 800;

/** Client-side input check; the server checks again. Returns a copy key or null. */
export function inputError(text: string): "error_input_empty" | "error_input_too_long" | null {
  if (!text.trim()) return "error_input_empty";
  if ([...text].length > MAX_MESSAGE_CHARS) return "error_input_too_long";
  return null;
}

/** Random demo ticket ID such as DEMO-7KQ2. */
export function demoTicketId(random: (n: number) => Uint8Array = (n) => crypto.getRandomValues(new Uint8Array(n))): string {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  return "DEMO-" + [...random(4)].map((b) => alphabet[b % alphabet.length]).join("");
}
