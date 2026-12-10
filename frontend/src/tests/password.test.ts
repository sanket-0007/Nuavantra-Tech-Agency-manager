import { describe, expect, it } from "vitest";
import { checkPassword, passwordsMatch } from "@/lib/password";

describe("password policy", () => {
  it("rejects short passwords", () => {
    const r = checkPassword("Ab1!xyz");
    expect(r.valid).toBe(false);
    expect(r.problems).toContain("At least 10 characters");
  });

  it("rejects missing character classes", () => {
    const r = checkPassword("alllowercase");
    expect(r.valid).toBe(false);
    expect(r.problems).toContain("One uppercase letter");
    expect(r.problems).toContain("One number");
    expect(r.problems).toContain("One symbol");
  });

  it("rejects common passwords even if they look complex", () => {
    const r = checkPassword("Password123!");
    expect(r.valid).toBe(false);
    expect(r.problems.join(" ")).toMatch(/too common/i);
  });

  it("accepts a strong password and scores it at least Good", () => {
    const r = checkPassword("Correct-Horse-9!");
    expect(r.valid).toBe(true);
    expect(r.score).toBeGreaterThanOrEqual(3);
    expect(["Good", "Strong"]).toContain(r.label);
  });

  it("scores longer passwords as Strong", () => {
    const r = checkPassword("Correct-Horse-Battery-9!");
    expect(r.valid).toBe(true);
    expect(r.score).toBe(4);
    expect(r.label).toBe("Strong");
  });

  it("scores an empty password as Too weak", () => {
    const r = checkPassword("");
    expect(r.valid).toBe(false);
    expect(r.score).toBe(0);
  });

  it("passwordsMatch requires non-empty equal strings", () => {
    expect(passwordsMatch("", "")).toBe(false);
    expect(passwordsMatch("abc", "abc")).toBe(true);
    expect(passwordsMatch("abc", "abd")).toBe(false);
  });
});
