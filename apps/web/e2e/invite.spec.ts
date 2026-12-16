import { axe, copy, expect, open, test } from "./fixtures";

const cases = [
  ["WRONG-CODE-123", "error_invite_invalid"],
  ["MOCK-EXPIRED-01", "error_invite_expired"],
  ["MOCK-REVOKED-01", "error_invite_revoked"],
  ["MOCK-DISABLED-1", "error_live_disabled"],
] as const;

test.describe("invite dialog with the mock live client @mock", () => {
  for (const [code, key] of cases) {
    test(`${key}`, async ({ page }) => {
      await open(page, "en");
      await page.getByRole("button", { name: copy.en.try_live_link }).click();
      const dialog = page.getByRole("dialog", { name: copy.en.invite_dialog_title });
      await dialog.getByLabel(copy.en.invite_code_label).fill(code);
      await dialog.getByRole("button", { name: copy.en.invite_submit }).click();
      await expect(dialog.getByRole("alert")).toHaveText(copy.en[key]);
      await expect(dialog).not.toContainText(code.replace(/\s/g, "") + " ");
      await dialog.getByRole("button", { name: copy.en.invite_cancel }).click();
      await expect(page.getByTestId("mode-badge")).toHaveText(copy.en.mode_sample_badge);
    });
  }

  test("too many attempts disables submit", async ({ page }) => {
    await open(page, "en");
    await page.getByRole("button", { name: copy.en.try_live_link }).click();
    const dialog = page.getByRole("dialog", { name: copy.en.invite_dialog_title });
    await dialog.getByLabel(copy.en.invite_code_label).fill("MOCK-ATTEMPTS-1");
    await dialog.getByRole("button", { name: copy.en.invite_submit }).click();
    await expect(dialog.getByRole("alert")).toHaveText(copy.en.error_invite_attempts);
    await expect(dialog.getByRole("button", { name: copy.en.invite_submit })).toBeDisabled();
  });

  test("valid code switches to live mode; input limits; reset returns to sample", async ({ page }) => {
    await open(page, "en");
    await page.getByRole("button", { name: copy.en.try_live_link }).click();
    const dialog = page.getByRole("dialog", { name: copy.en.invite_dialog_title });
    await dialog.getByLabel(copy.en.invite_code_label).fill("MOCK-VALID-0001");
    await dialog.getByRole("button", { name: copy.en.invite_submit }).click();
    await expect(dialog).toBeHidden();
    await expect(page.getByTestId("mode-badge")).toHaveText(copy.en.mode_live_badge);
    const input = page.getByRole("textbox", { name: copy.en.input_label });
    await page.getByRole("button", { name: copy.en.send_button }).click();
    await expect(page.getByRole("alert").filter({ hasText: copy.en.error_input_empty })).toBeVisible();
    await input.fill("a".repeat(801));
    await page.getByRole("button", { name: copy.en.send_button }).click();
    await expect(page.getByRole("alert").filter({ hasText: copy.en.error_input_too_long })).toBeVisible();
    await input.fill("Do you ship to Okinawa?");
    await page.getByRole("button", { name: copy.en.send_button }).click();
    await expect(page.locator(".message-assistant .text")).toHaveText("Mock live answer.");
    await axe(page);
    await page.getByRole("button", { name: copy.en.reset_button }).click();
    await expect(page.getByTestId("mode-badge")).toHaveText(copy.en.mode_sample_badge);
    await expect(input).toHaveCount(0);
  });
});
