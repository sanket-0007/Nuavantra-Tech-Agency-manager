/* Shared helpers for the Playwright e2e suite (local emulators only). */
import { createHmac } from "node:crypto";
import { readFileSync } from "node:fs";
import { expect, type Page } from "@playwright/test";

export const OWNER_PASSWORD = "E2eOwnerPassw0rd!xyz";
export const EMPLOYEE_PASSWORD = "E2eEmpPassw0rd!xyz";

/** Unique per call — a process-constant email collides across specs in one run. */
export function uniqueEmail(prefix: string): string {
  return `${prefix}+${Date.now()}-${Math.floor(Math.random() * 1_000_000)}@e2e.nuavantra.dev`;
}
export const SUPERADMIN_EMAIL = process.env.E2E_SUPERADMIN_EMAIL || "superadmin@e2e.nuavantra.dev";
export const SUPERADMIN_PASSWORD = "E2eSuperPassw0rd!xyz";

/** Minimal base32 (RFC 4648) decoder for TOTP secrets. */
function base32Decode(secret: string): Buffer {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = 0;
  let value = 0;
  const out: number[] = [];
  for (const ch of secret.toUpperCase().replace(/=+$/, "")) {
    const idx = alphabet.indexOf(ch);
    if (idx === -1) continue;
    value = (value << 5) | idx;
    bits += 5;
    if (bits >= 8) {
      out.push((value >>> (bits - 8)) & 0xff);
      bits -= 8;
    }
  }
  return Buffer.from(out);
}

/** Current 6-digit TOTP for a base32 secret (same algorithm as pyotp). */
export function totpCode(secret: string): string {
  const counter = Math.floor(Date.now() / 30_000);
  const msg = Buffer.alloc(8);
  msg.writeBigUInt64BE(BigInt(counter));
  const digest = createHmac("sha1", base32Decode(secret)).update(msg).digest();
  const offset = digest[19] & 0xf;
  const code =
    (((digest[offset] & 0x7f) << 24) |
      (digest[offset + 1] << 16) |
      (digest[offset + 2] << 8) |
      digest[offset + 3]) %
    1_000_000;
  return String(code).padStart(6, "0");
}

/**
 * Verification emails: the fireemu auth emulator prints
 *   "To verify the email address <addr>, follow this link: http://localhost:9099/emulator/action?…"
 * to its stdout, which run.sh tees into FIREEMU_LOG. Fall back to the HTTP
 * inbox endpoints if the log line is not there.
 */
export async function findVerificationLink(page: Page, email: string): Promise<string> {
  const logPath = process.env.FIREEMU_LOG || "/tmp/fireemu-e2e.log";
  const inboxUrls = ["http://localhost:9099/__/emails", "http://localhost:9099/emulator/emails"];
  for (let i = 0; i < 45; i++) {
    let link = linkFromLog(logPath, email);
    if (!link) {
      for (const url of inboxUrls) {
        const body = await page.request
          .get(url)
          .then((r) => (r.ok() ? r.text() : ""))
          .catch(() => "");
        link = extractVerificationLink(body, email);
        if (link) break;
      }
    }
    if (link) return link;
    await page.waitForTimeout(1000);
  }
  throw new Error(`No verification link for ${email} (log + inbox empty)`);
}

/** Open the emulator verification link (marks the user verified) and return to the app. */
export async function verifyEmailThroughInbox(page: Page, email: string): Promise<void> {
  const link = await findVerificationLink(page, email);
  await page.goto(link).catch(() => {});
  await page.waitForLoadState("domcontentloaded").catch(() => {});
  // Emulator action page applies the code; give it a moment, then return to the app.
  await page.waitForTimeout(1500);
  await page.goto("/verify-email");
  // Retry "I've verified" until the app navigates away (registration completes).
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline && /verify-email/.test(page.url())) {
    const btn = page.getByRole("button", { name: /I've verified/i });
    if ((await btn.isVisible().catch(() => false)) && (await btn.isEnabled().catch(() => false))) {
      await btn.click().catch(() => {});
    }
    await page.waitForTimeout(1500);
  }
  if (/verify-email/.test(page.url())) {
    const body = (await page.locator("body").innerText().catch(() => "")).slice(0, 500);
    throw new Error(`Still on verify-email after clicking through. url=${page.url()} body=${body}`);
  }
}

function linkFromLog(logPath: string, email: string): string | null {
  let content = "";
  try {
    content = readFileSync(logPath, "utf8");
  } catch {
    return null;
  }
  const lines = content.split("\n").filter((l) => l.includes(email) && l.includes("follow this link:"));
  if (!lines.length) return null;
  const match = lines[lines.length - 1].match(/follow this link: (\S+)/);
  return match ? match[1] : null;
}

function extractVerificationLink(body: string, email: string): string | null {
  if (!body) return null;
  const entries = safeJson<Array<Record<string, unknown>>>(body);
  const scopes: string[] = entries
    ? entries
        .filter((e) => JSON.stringify(e).includes(email))
        .map((e) => [e.html, e.text, e.link].filter(Boolean).join("\n"))
    : [body.includes(email) ? body : ""];
  for (const scope of scopes) {
    if (!scope) continue;
    const escaped = scope.replace(/&amp;/g, "&");
    const match = escaped.match(/https?:\/\/[^\s"'<>]*\/(?:__\/auth|emulator)\/action\?[^\s"'<>]+/);
    if (match) return match[0];
    const oob = escaped.match(/oobCode=([A-Za-z0-9_-]+)/);
    const mode = escaped.match(/mode=([A-Za-z0-9_]+)/);
    if (oob && mode) {
      return `http://localhost:9099/emulator/action?mode=${mode[1]}&oobCode=${oob[1]}`;
    }
  }
  return null;
}

function safeJson<T>(body: string): T | null {
  try {
    const parsed: unknown = JSON.parse(body);
    return Array.isArray(parsed) ? (parsed as T) : null;
  } catch {
    return null;
  }
}

/** Full owner signup: form → verify email → complete registration → admin dashboard. */
export async function signupOwner(page: Page, opts?: { email?: string; password?: string; agency?: string }): Promise<string> {
  // Unique per call so multiple spec files in one run never collide.
  const email = opts?.email ?? `owner+${Date.now()}+${Math.floor(Math.random() * 1e6)}@e2e.nuavantra.dev`;
  const password = opts?.password ?? OWNER_PASSWORD;
  const agency = opts?.agency ?? `E2E Agency ${Date.now()}`;
  await page.goto("/signup");
  await page.getByLabel("Agency name").fill(agency);
  await page.getByLabel("Your name").fill("E2E Owner");
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.locator("#tosAccepted").check();
  await page.getByRole("button", { name: "Create Agency Account" }).click();
  await page.waitForURL(/verify-email/, { timeout: 30_000 });
  await verifyEmailThroughInbox(page, email);
  return email;
}

/** Login through a role login page (ids are `${role}-email` / `${role}-password`). */
export async function loginAs(
  page: Page,
  role: "agencyAdmin" | "employee" | "superAdmin",
  email: string,
  password: string
): Promise<void> {
  const path =
    role === "superAdmin" ? "/nuavantra-admin/login" : role === "employee" ? "/employee-login" : "/admin-login";
  await page.goto(path);
  await page.locator(`#${role}-email`).fill(email);
  await page.locator(`#${role}-password`).fill(password);
  await page.getByRole("button", { name: /sign in|log in/i }).click();
}

/** Wait until the authenticated dashboard shell is mounted (account menu only exists there). */
export async function expectDashboard(page: Page): Promise<void> {
  await expect(page.getByRole("button", { name: "Account menu" })).toBeVisible({ timeout: 30_000 });
}

/** Create a client through the UI and wait for it to appear. */
export async function createClient(page: Page, name: string): Promise<void> {
  await page.goto("/admin/clients");
  await expectDashboard(page);
  await page.getByRole("button", { name: "New client" }).click();
  await page.locator("#client-name").fill(name);
  await page.getByRole("button", { name: "Create client" }).click();
  await expect(page.getByText(name).first()).toBeVisible({ timeout: 30_000 });
}

/** Create an invite from the dashboard panel and return the join URL. */
export async function createInviteLink(page: Page, email: string): Promise<string> {
  await page.goto("/admin");
  await expectDashboard(page);
  await page.locator("#invite-email").fill(email);
  await page.locator("#invite-name").fill("E2E Teammate");
  await page.locator("#invite-role").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Create invite" }).click();
  const joinCode = page.locator("code", { hasText: "/join/" });
  await expect(joinCode).toBeVisible({ timeout: 30_000 });
  return (await joinCode.innerText()).trim();
}

/** Full employee join: signup via join link → verify email → accept → employee dashboard. */
export async function joinEmployee(
  browser: import("@playwright/test").Browser,
  joinUrl: string,
  email: string,
  password: string
): Promise<import("@playwright/test").BrowserContext> {
  const context = await browser.newContext();
  const p = await context.newPage();
  await p.goto(joinUrl);
  await p.locator("#join-name").fill("E2E Teammate");
  await p.locator("#join-email").fill(email);
  await p.locator("#join-password").fill(password);
  await p.locator("#join-confirm").fill(password);
  await p.getByRole("button", { name: "Create account & join" }).click();
  await p.waitForURL(/verify-email/, { timeout: 30_000 });
  const link = await findVerificationLink(p, email);
  await p.goto(link).catch(() => {});
  await p.waitForTimeout(1500);
  await p.goto(joinUrl);
  await p.getByRole("button", { name: "Accept invite & join" }).click();
  await p.waitForURL((u) => u.pathname.startsWith("/employee"), { timeout: 30_000 });
  await expectDashboard(p);
  return context;
}

/** TOTP secret printed by create_superadmin.py --enroll-totp (captured in the fireemu log). */
export function readSuperadminSecret(): string {
  const logPath = process.env.FIREEMU_LOG || "/tmp/fireemu-e2e.log";
  try {
    const content = readFileSync(logPath, "utf8");
    const matches = [...content.matchAll(/SECRET=([A-Z2-7]{16,})/g)];
    if (matches.length) return matches[matches.length - 1][1];
  } catch {
    /* fall through */
  }
  throw new Error("Superadmin TOTP SECRET not found in the fireemu log");
}
