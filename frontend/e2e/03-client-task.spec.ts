import { expect, test } from "@playwright/test";
import { expectDashboard, signupOwner } from "./helpers";

/**
 * Core agency work in a real browser: create a client, create a task,
 * move it between columns (optimistic versioning via the API).
 */
test("owner creates a client and a task, then moves the task", async ({ page }) => {
  await signupOwner(page);
  await expectDashboard(page);

  // --- Clients -------------------------------------------------------------
  await page.goto("/admin/clients");
  await expectDashboard(page);
  await page.getByRole("button", { name: "New client" }).click();
  await page.locator("#client-name").fill(`Acme E2E ${Date.now()}`);
  await page.locator("#client-notes").fill("Created by the Playwright e2e suite.");
  await page.getByRole("button", { name: "Create client" }).click();
  const clientRow = page.getByText(/Acme E2E \d+/).first();
  await expect(clientRow).toBeVisible({ timeout: 30_000 });

  // --- Tasks ---------------------------------------------------------------
  const taskTitle = `E2E task ${Date.now()}`;
  await page.goto("/admin/tasks");
  await expectDashboard(page);
  await page.getByRole("button", { name: "New task" }).click();
  await page.locator("#new-task-title").fill(taskTitle);
  // First column default; create it.
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const card = page.getByRole("button", { name: `Open task ${taskTitle}` });
  await expect(card).toBeVisible({ timeout: 30_000 });

  // --- Move via the task detail status select ------------------------------
  console.log("STEP: opening task detail");
  await card.dispatchEvent("click");
  console.log("STEP: locating status select");
  const statusSelect = page.locator("#td-status");
  await expect(statusSelect).toBeVisible();
  const options = await statusSelect.locator("option").allTextContents();
  expect(options.length).toBeGreaterThan(1);
  console.log("STEP: selectOption", options);
  await statusSelect.selectOption({ index: options.length - 1 });
  console.log("STEP: selectOption done");

  // Column change is visible on the board after the mutation lands.
  console.log("STEP: goto board");
  await page.goto("/admin/tasks");
  await expectDashboard(page);
  const movedCard = page.getByRole("button", { name: `Open task ${taskTitle}` });
  await expect(movedCard).toBeVisible();
  // It now sits in the last column of the board.
  const columns = page.locator("[data-column]");
  const lastColumn = columns.last();
  await expect(lastColumn).toContainText(taskTitle, { timeout: 30_000 });
});
