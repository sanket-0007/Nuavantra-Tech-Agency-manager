import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import ClientsPage from "@/features/admin/ClientsPage";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api", () => ({
  api: apiMock,
  apiUrl: vi.fn((p: string) => `/api/v1${p}`),
  ApiError: class ApiError extends Error {
    code: string;
    status: number;
    constructor(message: string, code = "UNKNOWN", status = 500) {
      super(message);
      this.code = code;
      this.status = status;
    }
  }
}));

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    me: {
      user: { uid: "admin1", email: "admin@x.com", displayName: "Ada", role: "agencyAdmin" },
      agency: { id: "ag1", name: "Test Agency", status: "active" }
    },
    signOut: vi.fn(),
    loadMe: vi.fn()
  })
}));

const sampleLink = {
  id: "lnk1",
  label: "Meta Ads Manager",
  url: "https://ads.facebook.com/manage",
  kind: "meta_ads",
  addedBy: "admin1",
  addedAt: "2026-12-08T00:00:00Z"
};

const sampleClient = {
  id: "c1",
  name: "Acme Co",
  status: "active",
  ownerId: null,
  brandKit: { logoUrl: null, colors: [], fonts: [], guidelines: "" },
  notes: "Big account",
  createdAt: "2026-12-01T00:00:00Z",
  updatedAt: "2026-12-01T00:00:00Z",
  isDeleted: false,
  liveLinks: [sampleLink]
};

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/admin/clients"]}>
        <ClientsPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("ClientsPage", () => {
  beforeEach(() => {
    apiMock.mockReset();
  });

  it("lists clients from the API", async () => {
    apiMock.mockResolvedValue({ items: [sampleClient], nextCursor: null });
    renderPage();
    expect(await screen.findByText("Acme Co")).toBeInTheDocument();
    // "active" also appears as the agency badge in the shell — at least the client badge shows
    expect(screen.getAllByText("active").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Big account")).toBeInTheDocument();
    // real API path was called
    expect(apiMock).toHaveBeenCalledWith(expect.stringContaining("/clients?"));
  });

  it("creates a client through the form", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path.startsWith("/clients?")) return Promise.resolve({ items: [], nextCursor: null });
      if (path === "/clients") return Promise.resolve({ ...sampleClient, name: "New One" });
      return Promise.resolve({ items: [], nextCursor: null });
    });
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: /new client/i }));
    fireEvent.change(screen.getByLabelText(/client name/i), { target: { value: "New One" } });
    fireEvent.click(screen.getByRole("button", { name: /create client/i }));
    await waitFor(() => expect(apiMock).toHaveBeenCalledWith("/clients", expect.objectContaining({ method: "POST" })));
    const postBody = apiMock.mock.calls.find((c) => c[0] === "/clients")?.[1]?.body;
    expect(postBody.name).toBe("New One");
    expect(postBody.brandKit).toBeDefined();
  });

  it("deletes a client after confirmation", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    apiMock.mockImplementation((path: string) => {
      if (path.startsWith("/clients?")) return Promise.resolve({ items: [sampleClient], nextCursor: null });
      return Promise.resolve(undefined);
    });
    renderPage();
    fireEvent.click(await screen.findByText("Acme Co"));
    fireEvent.click(screen.getByRole("button", { name: /delete/i }));
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith("/clients/c1", expect.objectContaining({ method: "DELETE" }))
    );
  });

  it("shows server validation errors on the form", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path.startsWith("/clients?")) return Promise.resolve({ items: [], nextCursor: null });
      return Promise.reject(new Error("Invalid colour 'red' — use hex like #1a2b3c"));
    });
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: /new client/i }));
    fireEvent.change(screen.getByLabelText(/client name/i), { target: { value: "Bad" } });
    fireEvent.click(screen.getByRole("button", { name: /create client/i }));
    expect(await screen.findByText(/use hex like/i)).toBeInTheDocument();
  });

  it("opens Live Links panel with safe Open Live Data anchors", async () => {
    apiMock.mockResolvedValue({ items: [sampleClient], nextCursor: null });
    renderPage();
    fireEvent.click(await screen.findByTestId("live-links-c1"));
    const panel = await screen.findByTestId("live-links-panel");
    expect(panel).toHaveTextContent("Live links — Acme Co");

    const anchor = screen.getByTestId("live-link-meta_ads") as HTMLAnchorElement;
    expect(anchor.getAttribute("href")).toBe("https://ads.facebook.com/manage");
    expect(anchor.getAttribute("target")).toBe("_blank");
    expect(anchor.getAttribute("rel")).toBe("noopener noreferrer");
    expect(anchor).toHaveTextContent("Open Live Data");
  });

  it("adds a live link through the panel", async () => {
    apiMock.mockImplementation((path: string, opts?: { method?: string; body?: unknown }) => {
      if (opts?.method === "POST" && path === "/clients/c1/links") {
        return Promise.resolve({ ...sampleLink, id: "lnk2", ...(opts.body as object) });
      }
      if (path.startsWith("/clients?")) {
        return Promise.resolve({ items: [sampleClient], nextCursor: null });
      }
      return Promise.resolve({ items: [], nextCursor: null });
    });
    renderPage();
    fireEvent.click(await screen.findByTestId("live-links-c1"));
    await screen.findByTestId("live-links-panel");

    fireEvent.change(screen.getByTestId("live-link-label"), {
      target: { value: "GA4 property" }
    });
    fireEvent.change(screen.getByTestId("live-link-url"), {
      target: { value: "https://analytics.google.com/analytics" }
    });
    fireEvent.change(screen.getByTestId("live-link-kind"), {
      target: { value: "ga4" }
    });
    fireEvent.click(screen.getByTestId("live-link-add"));
    await waitFor(() => {
      const post = apiMock.mock.calls.find(
        ([p, o]) => p === "/clients/c1/links" && o?.method === "POST"
      );
      expect(post).toBeTruthy();
      expect(post![1].body).toEqual({
        label: "GA4 property",
        url: "https://analytics.google.com/analytics",
        kind: "ga4"
      });
    });
  });

  it("surfaces the server's malicious-URL rejection", async () => {
    apiMock.mockImplementation((path: string, opts?: { method?: string }) => {
      if (opts?.method === "POST" && path === "/clients/c1/links") {
        return Promise.reject(new Error("url must use https://."));
      }
      if (path.startsWith("/clients?")) {
        return Promise.resolve({ items: [sampleClient], nextCursor: null });
      }
      return Promise.resolve({ items: [], nextCursor: null });
    });
    renderPage();
    fireEvent.click(await screen.findByTestId("live-links-c1"));
    await screen.findByTestId("live-links-panel");
    fireEvent.change(screen.getByTestId("live-link-label"), { target: { value: "Bad" } });
    fireEvent.change(screen.getByTestId("live-link-url"), {
      target: { value: "javascript:alert(1)" }
    });
    fireEvent.click(screen.getByTestId("live-link-add"));
    expect(await screen.findByText(/must use https/i)).toBeInTheDocument();
  });

  it("removes a live link", async () => {
    apiMock.mockImplementation((path: string, opts?: { method?: string }) => {
      if (opts?.method === "DELETE" && path === "/clients/c1/links/lnk1") {
        return Promise.resolve(undefined);
      }
      if (path.startsWith("/clients?")) {
        return Promise.resolve({ items: [sampleClient], nextCursor: null });
      }
      return Promise.resolve({ items: [], nextCursor: null });
    });
    renderPage();
    fireEvent.click(await screen.findByTestId("live-links-c1"));
    await screen.findByTestId("live-links-panel");
    fireEvent.click(screen.getByLabelText("Remove link Meta Ads Manager"));
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/clients/c1/links/lnk1",
        expect.objectContaining({ method: "DELETE" })
      )
    );
  });
});
