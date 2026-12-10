import { defineConfig } from "vitest/config";

/**
 * Firestore SECURITY RULES tests — run ONLY against the emulator:
 *   npm run test:rules
 * (requires Java + firebase-tools; CI runs this job.)
 */
export default defineConfig({
  test: {
    globals: true,
    environment: "node",
    include: ["tests/rules/**/*.test.ts"],
    testTimeout: 30000,
    hookTimeout: 30000
  }
});
