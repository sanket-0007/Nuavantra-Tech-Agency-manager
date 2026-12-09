import { expect, test } from "@playwright/test";
import { createClient, expectDashboard, signupOwner } from "./helpers";

/**
 * Admin work in a real browser: approvals quick-log, CSV metrics import with
 * undo, and a finance invoice — all against the live backend + emulator.
 */
test("owner logs an approval, imports CSV metrics with undo, creates an invoice", async ({
  page
}) => {
  await signupOwner(page);
  await expectDashboard(page);
  const clientName = `CSV Client ${Date.now()}`;
  await createClient(page, clientName);

  // --- Approvals quick-log -------------------------------------------------
  await page.goto("/admin/approvals");
  await expectDashboard(page);
  const approvalTitle = `E2E approval ${Date.now()}`;
  await page.getByRole("button", { name: "Log sent-to-client" }).click();
  await expect(page.getByTestId("log-approval-form")).toBeVisible();
  await page.locator("#appr-title").fill(approvalTitle);
  await page.locator("#appr-client").selectOption({ label: clientName });
  await page.getByTestId("approval-submit").click();
  await expect(page.getByTestId("approval-row").filter({ hasText: approvalTitle })).toBeVisible({
    timeout: 30_000
  });

  // --- CSV import with undo ------------------------------------------------
  const csv = [
    "date,platform,client,clicks,spend",
    "2026-12-01,google ads,e2e-csv-client,12,4.5",
    "2026-12-02,meta ads,e2e-csv-client,7,2.25"
  ].join("\n");
  await page.goto("/admin/metrics");
  await expectDashboard(page);
  await page.getByTestId("csv-file-input").setInputFiles({
    name: "e2e-metrics.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(csv, "utf8")
  });
  await expect(page.getByTestId("csv-preview")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("csv-preview")).toContainText("Ready to import");
  await page.getByTestId("csv-commit").click();
  const result = page.getByTestId("csv-result");
  await expect(result).toContainText("Imported 2 row(s)", { timeout: 30_000 });

  // Undo removes the whole batch (UI clears the result and the rows).
  await page.getByTestId("csv-undo").click();
  await expect(result).toBeHidden({ timeout: 30_000 });
  await expect(page.getByText("e2e-csv-client").first()).toBeHidden({ timeout: 30_000 });

  // --- Finance invoice -----------------------------------------------------
  await page.goto("/admin/finance");
  await expectDashboard(page);
  await page.getByRole("button", { name: "New invoice" }).click();
  await expect(page.getByTestId("invoice-form")).toBeVisible();
  await page.locator("#inv-client").selectOption({ label: clientName });
  await page.locator("#inv-amount").fill("1250.50");
  await page.locator("#inv-issue").fill("2026-12-01");
  await page.locator("#inv-due").fill("2026-12-31");
  await page.getByRole("button", { name: "Create draft invoice" }).click();
  await expect(page.getByTestId("invoice-row").filter({ hasText: "1,250.50" })).toBeVisible({
    timeout: 30_000
  });
});
