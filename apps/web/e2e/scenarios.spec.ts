import { axe, copy, expect, isMobile, open, policies, samples, tabTo, test, type Scenario } from "./fixtures";
import type { Page } from "@playwright/test";

const LANGS = ["en", "ja"] as const;
const scenario = (lang: "en" | "ja", id: string) => samples[lang].find((s) => s.scenario_id === id)!;
const assistantSteps = (s: Scenario) => s.steps.filter((step) => step.role === "assistant");

async function expectSourcesOpen(page: Page, lang: "en" | "ja", sourceIds: string[]) {
  for (const id of sourceIds) {
    const p = policies.find((x) => x.source_id === id)!;
    if (isMobile(page)) {
      await page.getByRole("button", { name: copy[lang].sources_button.replace("{count}", String(sourceIds.length)) }).click();
      const drawer = page.getByRole("dialog", { name: copy[lang].sources_heading });
      await expect(drawer).toBeVisible();
      await expect(drawer).toContainText(p.body);
      await page.keyboard.press("Escape");
      await expect(drawer).toBeHidden();
    } else {
      const panel = page.locator(".sources-panel");
      await panel.getByRole("button", { name: `${copy[lang].source_open}: ${p.title}`, exact: true }).click();
      const dialog = page.getByRole("dialog", { name: p.title });
      await expect(dialog.locator(".passage-body")).toHaveText(p.body);
      await expect(dialog).toContainText(copy[lang].source_version.replace("{version}", String(p.version)));
      await dialog.getByRole("button", { name: copy[lang].close_button }).click();
      await expect(dialog).toBeHidden();
    }
  }
}

for (const lang of LANGS) {
  test.describe(`sample scenarios ${lang}`, () => {
    test(`policy question (${lang})`, async ({ page }) => {
      await open(page, lang);
      const s = scenario(lang, "policy-question");
      await page.getByRole("button", { name: s.title }).click();
      const [answer] = assistantSteps(s);
      await expect(page.locator(".message-assistant .text")).toHaveText(answer!.text!);
      await expect(page.getByText(copy[lang].scenario_done)).toBeVisible();
      await expectSourcesOpen(page, lang, answer!.source_ids!);
      await axe(page);
    });

    test(`order status (${lang})`, async ({ page }) => {
      await open(page, lang);
      const s = scenario(lang, "order-status");
      await page.getByRole("button", { name: s.title }).click();
      await expect(page.locator(".message-assistant")).toHaveCount(1);
      await expect(page.getByText(copy[lang].scenario_waiting_order)).toBeVisible();
      // A wrong code gives the generic not-found message.
      await page.getByLabel(copy[lang].order_id_label).fill("YZ-24002");
      await page.getByLabel(copy[lang].verification_code_label).fill("0000");
      await page.getByRole("button", { name: copy[lang].order_lookup_button }).click();
      await expect(page.getByRole("alert").filter({ hasText: copy[lang].error_order_not_found })).toBeVisible();
      await page.getByRole("button", { name: copy[lang].order_use_sample }).click();
      await page.getByRole("button", { name: copy[lang].order_lookup_button }).click();
      await expect(page.getByTestId("order-details")).toContainText("YZ-24002");
      const final = assistantSteps(s).at(-1)!;
      await expect(page.locator(".message-assistant .text").last()).toHaveText(final.text!);
      await expectSourcesOpen(page, lang, final.source_ids!);
      await axe(page);
    });

    test(`damaged item with ticket (${lang})`, async ({ page }) => {
      await open(page, lang);
      const s = scenario(lang, "damaged-item");
      await page.getByRole("button", { name: s.title }).click();
      await expect(page.getByTestId("typing")).toBeVisible();
      await expect(page.locator(".message-assistant")).toHaveCount(1);
      await page.getByRole("button", { name: copy[lang].order_use_sample }).click();
      await page.getByRole("button", { name: copy[lang].order_lookup_button }).click();
      await expect(page.getByRole("heading", { name: copy[lang].ticket_heading })).toBeVisible();
      const draft = assistantSteps(s).at(-1)!.actions!.find((a) => a.type === "ticket_draft")!;
      const summary = page.getByLabel(copy[lang].ticket_summary_label);
      await expect(summary).toHaveValue(draft.summary!);
      await axe(page);
      await summary.fill(`${draft.summary} (edited)`);
      await page.getByRole("button", { name: copy[lang].ticket_confirm_button }).click();
      await expect(page.getByRole("heading", { name: copy[lang].ticket_receipt })).toBeFocused();
      await expect(page.getByTestId("ticket-id")).toHaveText(/^DEMO-[A-Z2-9]{4}$/);
      await expectSourcesOpen(page, lang, ["pol-damage-" + lang]);
      await page.getByRole("button", { name: copy[lang].reset_button }).first().click();
      await expect(page.locator(".message")).toHaveCount(0);
      await expect(page.getByRole("status")).toHaveText(copy[lang].reset_notice);
    });
  });
}

test("sample mode has no free-form input @desktop", async ({ page }) => {
  await open(page, "en");
  await expect(page.getByRole("textbox", { name: copy.en.input_label })).toHaveCount(0);
  await expect(page.getByText(copy.en.sample_input_disabled)).toBeVisible();
  await axe(page);
});

test("production build: invite dialog reports live AI off, offline", async ({ page }) => {
  await open(page, "en");
  await page.getByRole("button", { name: copy.en.try_live_link }).click();
  const dialog = page.getByRole("dialog", { name: copy.en.invite_dialog_title });
  await expect(dialog.getByLabel(copy.en.invite_code_label)).toBeFocused();
  await dialog.getByLabel(copy.en.invite_code_label).fill("ABCDE-FGHIJ");
  await dialog.getByRole("button", { name: copy.en.invite_submit }).click();
  await expect(dialog.getByRole("alert")).toHaveText(copy.en.error_live_disabled);
  await axe(page);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("button", { name: copy.en.try_live_link })).toBeFocused();
});

for (const lang of LANGS) {
  test(`keyboard only: all three scenarios (${lang}) @desktop`, async ({ page }) => {
    await open(page, lang);
    const kb = page.keyboard;
    // Policy question.
    await tabTo(page, page.getByRole("button", { name: scenario(lang, "policy-question").title }));
    await kb.press("Enter");
    await expect(page.getByText(copy[lang].scenario_done)).toBeVisible();
    const firstSource = page.locator(".sources-panel").getByRole("button", { name: copy[lang].source_open }).first();
    await tabTo(page, firstSource);
    await kb.press("Enter");
    await expect(page.locator("dialog[open] h2")).toBeFocused();
    await kb.press("Escape");
    await expect(firstSource).toBeFocused();

    // Order status: type the details.
    await tabTo(page, page.getByRole("button", { name: scenario(lang, "order-status").title }));
    await kb.press("Enter");
    await expect(page.getByText(copy[lang].scenario_waiting_order)).toBeVisible();
    await tabTo(page, page.getByLabel(copy[lang].order_id_label));
    await kb.type("YZ-24002");
    await kb.press("Tab");
    await kb.type("7360");
    await kb.press("Enter");
    await expect(page.getByTestId("order-details")).toContainText("YZ-24002");
    await expect(page.getByText(copy[lang].scenario_done)).toBeVisible();

    // Damaged item: fill sample details, edit, confirm.
    await tabTo(page, page.getByRole("button", { name: scenario(lang, "damaged-item").title }));
    await kb.press("Enter");
    const useSample = page.getByRole("button", { name: copy[lang].order_use_sample });
    await expect(useSample).toBeVisible();
    await tabTo(page, useSample);
    await kb.press("Enter");
    await tabTo(page, page.getByRole("button", { name: copy[lang].order_lookup_button }));
    await kb.press("Enter");
    const summary = page.getByLabel(copy[lang].ticket_summary_label);
    await expect(summary).toBeVisible();
    await tabTo(page, summary, 80);
    await kb.press("End");
    await kb.type(" OK");
    await tabTo(page, page.getByRole("button", { name: copy[lang].ticket_confirm_button }));
    await kb.press("Enter");
    await expect(page.getByRole("heading", { name: copy[lang].ticket_receipt })).toBeFocused();
  });
}
