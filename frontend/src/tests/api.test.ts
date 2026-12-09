import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "@/lib/api";

// The API client reads the Firebase auth singleton lazily — stub it so no
// Firebase app is ever initialised inside unit tests.
vi.mock("@/lib/firebase", () => ({
  API_BASE_URL: "http://api.test/api/v1",
  getFirebaseAuth: () => ({ currentUser: null }),
  getFirebaseApp: () => ({}),
  getAppCheckToken: () => Promise.resolve(null)
}));

describe("api client", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("parses the standard error envelope into ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(
          JSON.stringify({
            error: {
              code: "AGENCY_SUSPENDED",
              message: "This workspace has been suspended.",
              request_id: "rid-9"
            }
          }),
          { status: 403, headers: { "Content-Type": "application/json" } }
        )
      )
    );

    await expect(api("/auth/me")).rejects.toMatchObject({
      code: "AGENCY_SUSPENDED",
      status: 403,
      requestId: "rid-9"
    });
  });

  it("throws NETWORK_ERROR when fetch fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      })
    );
    await expect(api("/auth/me")).rejects.toMatchObject({ code: "NETWORK_ERROR", status: 0 });
  });

  it("returns parsed JSON on success", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () =>
          new Response(JSON.stringify({ status: "ok" }), {
            status: 200,
            headers: { "Content-Type": "application/json" }
          })
      )
    );
    await expect(api("/health", { anonymous: true })).resolves.toEqual({ status: "ok" });
  });

  it("does not attach an Authorization header when anonymous", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) =>
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" }
      })
    );
    vi.stubGlobal("fetch", fetchMock);
    await api("/health", { anonymous: true });
    const headers = (fetchMock.mock.calls[0][1] as RequestInit).headers as Record<string, string>;
    expect(headers.Authorization).toBeUndefined();
  });

  it("maps unexpected500 bodies to UNKNOWN_ERROR without leaking internals", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () =>
          new Response(JSON.stringify({ detail: "Traceback (most recent call last)" }), {
            status: 500,
            headers: { "Content-Type": "application/json" }
          })
      )
    );
    const err = await api("/x").catch((e: ApiError) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).code).toBe("UNKNOWN_ERROR");
    expect((err as ApiError).message).not.toContain("Traceback");
  });
});
