import { expect, test } from "@playwright/test";
import { expectDashboard, signupOwner } from "./helpers";

/**
 * Data export requires re-authentication (§17.5): password → fresh token →
 * download. Runs the real Auth emulator's reauthenticate path.
 */
test("owner exports agency data after re-authenticating with a password", async ({ page }) => {
  await signupOwner(page);
  await expectDashboard(page);

  await page.goto("/admin/settings");
  await expectDashboard(page);
  const exportCard = page.getByTestId("settings-export");
  await expect(exportCard).toBeVisible();

  const downloadPromise = page.waitForEvent("download", { timeout: 60_000 });
  await page.getByTestId("export-json").click();
  await expect(page.getByTestId("export-modal")).toBeVisible();
  await page.getByTestId("export-password").fill("E2eOwnerPassw0rd!xyz");
  await page.getByTestId("export-confirm").click();

  const download = await downloadPromise;
  const filename = download.suggestedFilename();
  expect(filename).toMatch(/\.json$/);

  // The file itself must be real, parseable JSON with agency collections.
  const path = await download.path();
  expect(path).toBeTruthy();
  const stream = await download.createReadStream();
  const chunks: Buffer[] = [];
  for await (const chunk of stream) chunks.push(chunk as Buffer);
  const parsed = JSON.parse(Buffer.concat(chunks).toString("utf8")) as Record<string, unknown>;
  expect(Object.keys(parsed).length).toBeGreaterThan(0);
});
