import { expect, test } from "@playwright/test";
import {
  EMPLOYEE_PASSWORD,
  createInviteLink,
  expectDashboard,
  joinEmployee,
  signupOwner,
  uniqueEmail
} from "./helpers";

/**
 * Realtime presence + notifications between two live browser contexts:
 * employee checks in → owner's live team board updates; owner assigns a
 * task → employee's bell shows the unread notification.
 */
test("presence board and notifications update live across sessions", async ({
  page,
  browser
}) => {
  const empEmail = uniqueEmail("employee");
  // --- Owner invites an employee ------------------------------------------
  await signupOwner(page);
  await expectDashboard(page);
  const joinUrl = await createInviteLink(page, empEmail);
  const empContext = await joinEmployee(browser, joinUrl, empEmail, EMPLOYEE_PASSWORD);
  const empPage = await empContext.newPage();

  // --- Employee checks in --------------------------------------------------
  await empPage.goto("/employee");
  await expectDashboard(empPage);
  const workingBtn = empPage.getByRole("button", { name: /Working/ });
  await expect(workingBtn).toBeVisible();
  await workingBtn.click();

  // --- Owner's live team board shows them as working (realtime path) ------
  await page.goto("/admin");
  await expectDashboard(page);
  const board = page.getByTestId("team-board");
  await expect(board).toContainText("E2E Teammate", { timeout: 45_000 });
  await expect(board).toContainText("working", { timeout: 45_000 });

  // --- Owner assigns a task to the employee → notification -----------------
  const taskTitle = `Notify task ${Date.now()}`;
  await page.goto("/admin/tasks");
  await expectDashboard(page);
  await page.getByRole("button", { name: "New task" }).click();
  await page.locator("#new-task-title").fill(taskTitle);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const card = page.getByRole("button", { name: `Open task ${taskTitle}` });
  await expect(card).toBeVisible({ timeout: 30_000 });
  await card.dispatchEvent("click");
  const assignee = page.locator("#td-assignee");
  await expect(assignee).toBeVisible();
  await assignee.selectOption({ label: "E2E Teammate" });

  // --- Employee's bell shows the unread notification (realtime) -----------
  await expect(empPage.getByRole("button", { name: /Notifications, \d+ unread/ })).toBeVisible({
    timeout: 45_000
  });
  await empPage.getByRole("button", { name: /Notifications/ }).first().click();
  const notifMenu = empPage.getByRole("menu", { name: "Notifications" });
  await expect(notifMenu).toBeVisible();
  await expect(notifMenu).toContainText(taskTitle, { timeout: 30_000 });

  await empContext.close();
});
