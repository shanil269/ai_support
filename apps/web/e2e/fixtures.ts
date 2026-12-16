import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Locator, type Page } from "@playwright/test";

const data = (file: string) => JSON.parse(readFileSync(new URL(`../../../data/${file}`, import.meta.url), "utf8"));

export const copy = data("ui/copy.json") as Record<"en" | "ja", Record<string, string>>;
export const samples = {
  en: data("samples/samples.en.json").scenarios,
  ja: data("samples/samples.ja.json").scenarios,
} as Record<"en" | "ja", Scenario[]>;
export const policies = [...data("knowledge/policies.en.json"), ...data("knowledge/policies.ja.json")] as Passage[];

export interface Passage { source_id: string; title: string; body: string; version: number }
export interface Scenario {
  scenario_id: string;
  title: string;
  steps: { role: string; text?: string; source_ids?: string[]; actions?: { type: string; order_id?: string; verification_code?: string; summary?: string }[] }[];
}

const STATIC_TYPES = new Set(["document", "script", "stylesheet", "image", "font", "manifest"]);

/**
 * Every test fails if the page makes any non-static request (fetch, XHR, socket,
 * beacon), any request to another origin, or any CSP violation.
 */
export const test = base.extend<{ guard: void }>({
  guard: [
    async ({ page, baseURL }, use) => {
      const problems: string[] = [];
      const origin = new URL(baseURL!).origin;
      page.on("request", (request) => {
        const url = new URL(request.url());
        if (url.protocol === "data:") return;
        if (url.origin !== origin) problems.push(`other origin: ${request.url()}`);
        if (!STATIC_TYPES.has(request.resourceType()) || request.method() !== "GET") {
          problems.push(`API-like request: ${request.method()} ${request.resourceType()} ${request.url()}`);
        }
      });
      page.on("console", (message) => {
        if (/Content Security Policy|Refused to/i.test(message.text())) problems.push(`CSP: ${message.text()}`);
      });
      page.on("pageerror", (error) => problems.push(`page error: ${error.message}`));
      await page.addInitScript(() => {
        document.addEventListener("securitypolicyviolation", (event) => {
          console.error(`Refused to load: CSP ${event.violatedDirective} ${event.blockedURI}`);
        });
      });
      await use();
      expect(problems, "no API requests, other origins, CSP violations, or page errors").toEqual([]);
    },
    { auto: true },
  ],
});
export { expect };

export async function axe(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  const bad = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(bad.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

export async function open(page: Page, lang: "en" | "ja") {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Support Desk AI");
  if (lang === "ja") {
    await page.getByRole("button", { name: `${copy.en.language_toggle} – ${copy.en.language_toggle_label}` }).click();
    await expect(page.getByRole("status")).toHaveText(copy.ja.language_change_notice);
    await expect(page.locator("html")).toHaveAttribute("lang", "ja");
  }
  await expect(page.getByTestId("mode-badge")).toHaveText(copy[lang].mode_sample_badge);
}

export function isMobile(page: Page): boolean {
  return (page.viewportSize()?.width ?? 1280) < 768;
}

/** Presses Tab until the target has focus (keyboard reachability), or fails. */
export async function tabTo(page: Page, target: Locator, max = 60) {
  for (let i = 0; i < max; i += 1) {
    if (await target.evaluate((el) => el === document.activeElement)) return;
    await page.keyboard.press("Tab");
  }
  throw new Error(`could not reach ${target} with Tab`);
}
