// Fictional shop content, read from /data at build time (single source of truth).
import copyFile from "@data/ui/copy.json";
import samplesEn from "@data/samples/samples.en.json";
import samplesJa from "@data/samples/samples.ja.json";
import policiesEn from "@data/knowledge/policies.en.json";
import policiesJa from "@data/knowledge/policies.ja.json";
import ordersFile from "@data/orders/orders.json";

export type Language = "en" | "ja";
export const LANGUAGES: readonly Language[] = ["en", "ja"];

export type CopyKey = keyof typeof copyFile.en;
type Copy = Record<CopyKey, string>;
const copies: Record<Language, Copy> = { en: copyFile.en, ja: copyFile.ja };

export function t(lang: Language, key: CopyKey, values: Record<string, string | number> = {}): string {
  return (copies[lang][key] ?? key).replace(/\{(\w+)\}/g, (_, name: string) => String(values[name] ?? `{${name}}`));
}


export type SampleAction =
  | { type: "request_order_details" }
  | { type: "order_lookup"; order_id: string; verification_code: string }
  | { type: "ticket_draft"; order_id: string; summary: string }
  | { type: "ticket_confirmed"; order_id: string };

export type SampleStep =
  | { role: "user"; text: string }
  | { role: "user"; event: "confirm_ticket" }
  | { role: "assistant"; text: string; source_ids: string[]; actions: SampleAction[] }
  | { role: "system"; copy_key: string; actions: SampleAction[] };

export interface Scenario {
  scenario_id: string;
  title: string;
  hint: string;
  steps: SampleStep[];
}

const samples: Record<Language, Scenario[]> = {
  en: samplesEn.scenarios as Scenario[],
  ja: samplesJa.scenarios as Scenario[],
};

export function scenarios(lang: Language): Scenario[] {
  return samples[lang];
}

export interface Passage {
  source_id: string;
  topic_id: string;
  language: Language;
  title: string;
  body: string;
  version: number;
  source_view: string;
}

const passages = new Map<string, Passage>(
  [...(policiesEn as Passage[]), ...(policiesJa as Passage[])].map((p) => [p.source_id, p]),
);

/** Returns the exact approved passage, or undefined for an unknown ID (never guessed). */
export function passage(sourceId: string): Passage | undefined {
  return passages.get(sourceId);
}

type Localized = { en: string; ja: string };

export interface Order {
  order_id: string;
  verification_code: string;
  status: keyof typeof ordersFile.status_labels;
  region: keyof typeof ordersFile.regions;
  order_date: string;
  shipped_date: string | null;
  delivered_date: string | null;
  delivery_estimate: { from: string; to: string } | null;
  tracking_number: string | null;
  last_tracking_update: { date: string; event: Localized } | null;
  items: { sku: string; name: Localized; quantity: number; unit_price_yen: number }[];
  total_yen: number;
}

const orders = ordersFile.orders as Order[];

/** Local stand-in for POST /orders/lookup: both fields must match, or nothing is returned. */
export function lookupOrder(orderId: string, code: string): Order | undefined {
  const id = orderId.trim().toUpperCase();
  const c = code.trim();
  return orders.find((o) => o.order_id === id && o.verification_code === c);
}

export function statusLabel(order: Order, lang: Language): string {
  return ordersFile.status_labels[order.status][lang];
}

export function regionLabel(order: Order, lang: Language): string {
  return ordersFile.regions[order.region][lang];
}
