import { describe, expect, it } from "vitest";
import { effectiveStatus } from "@/hooks/useRealtime";

describe("effectiveStatus", () => {
  const now = Date.parse("2026-12-08T12:00:00Z");

  it("keeps a fresh working heartbeat as working", () => {
    expect(
      effectiveStatus(
        { uid: "u1", status: "working", updatedAt: "2026-12-08T11:59:30Z" },
        now
      )
    ).toBe("working");
  });

  it("keeps a fresh paused heartbeat as paused", () => {
    expect(
      effectiveStatus(
        { uid: "u1", status: "paused", updatedAt: "2026-12-08T11:59:45Z" },
        now
      )
    ).toBe("paused");
  });

  it("flips stale heartbeats to offline", () => {
    expect(
      effectiveStatus(
        { uid: "u1", status: "working", updatedAt: "2026-12-08T11:50:00Z" },
        now
      )
    ).toBe("offline");
  });

  it("treats missing timestamps as offline", () => {
    expect(effectiveStatus({ uid: "u1", status: "working" }, now)).toBe("offline");
  });

  it("respects explicit offline", () => {
    expect(
      effectiveStatus(
        { uid: "u1", status: "offline", updatedAt: "2026-12-08T11:59:59Z" },
        now
      )
    ).toBe("offline");
  });
});
