/** Password policy + strength meter (brief §7): min 10 chars, upper, lower,
 * number, symbol; block common passwords. Pure functions → unit tested. */

export interface PasswordCheck {
  valid: boolean;
  score: 0 | 1 | 2 | 3 | 4; // 0 = invalid, 4 = strong
  label: "Too weak" | "Weak" | "Fair" | "Good" | "Strong";
  problems: string[];
}

/** Small blocklist of the most common passwords (extendable). */
const COMMON = new Set([
  "password",
  "password1",
  "password123",
  "passw0rd",
  "12345678",
  "123456789",
  "1234567890",
  "qwertyuiop",
  "letmein123",
  "welcome123",
  "admin12345",
  "iloveyou123",
  "nuavantra123",
  "changeme123",
  "football123",
  "monkey12345",
  "abc123456789",
  "sunshine123",
  "princess123",
  "superman123"
]);

export function checkPassword(password: string): PasswordCheck {
  const problems: string[] = [];
  const lower = password.toLowerCase();
  // Compare against the blocklist ignoring symbols/spacing ("Password123!" ~ "password123").
  const normalized = lower.replace(/[^a-z0-9]/g, "");

  if (password.length < 10) problems.push("At least 10 characters");
  if (!/[a-z]/.test(password)) problems.push("One lowercase letter");
  if (!/[A-Z]/.test(password)) problems.push("One uppercase letter");
  if (!/[0-9]/.test(password)) problems.push("One number");
  if (!/[^A-Za-z0-9]/.test(password)) problems.push("One symbol");
  if (COMMON.has(normalized) || COMMON.has(lower)) {
    problems.push("This password is too common — pick something unique");
  }

  const valid = problems.length === 0;
  let score: PasswordCheck["score"] = 0;
  if (valid) {
    let n = 2;
    if (password.length >= 14) n += 1;
    if (password.length >= 18 || (/[^A-Za-z0-9]/.test(password) && password.length >= 14)) n += 1;
    score = (n > 4 ? 4 : n) as PasswordCheck["score"];
  } else if (password.length >= 8 && /[a-z]/.test(password) && /[A-Z]/.test(password)) {
    score = 1;
  }

  const labels = ["Too weak", "Weak", "Fair", "Good", "Strong"] as const;
  return { valid, score, label: labels[score], problems };
}

export function passwordsMatch(a: string, b: string): boolean {
  return a.length > 0 && a === b;
}
