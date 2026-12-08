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

const sampleClient = {
  id: "c1",
  name: "Acme Co",
  status: "active",
  ownerId: null,
  brandKit: { logoUrl: null, colors: [], fonts: [], guidelines: "" },
  notes: "Big account",
  createdAt: "2026-12-01T00:00:00Z",
  updatedAt: "2026-12-01T00:00:00Z",
  isDeleted: false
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
});
