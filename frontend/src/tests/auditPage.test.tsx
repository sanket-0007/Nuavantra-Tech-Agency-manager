import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import AuditLogPage from "@/features/admin/AuditLogPage";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api", () => ({
  api: apiMock,
  apiUrl: vi.fn((p: string) => `/api/v1${p}`),
  ApiError: class ApiError extends Error {
    code: string;
    status: number;
    constructor(code: string, message: string, status: number) {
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

const employees = {
  items: [
    { id: "u1", name: "Priya", email: "priya@x.com" },
    { id: "u2", name: "Rahul", email: "rahul@x.com" }
  ],
  nextCursor: null
};

function entry(id: string, action: string, actorUid: string, extra: object = {}) {
  return {
    id,
    agencyId: "ag1",
    action,
    actorUid,
    entityType: "task",
    entityId: `t-${id}`,
    createdAt: "2026-12-08T10:00:00Z",
    ...extra
  };
}

const page1 = {
  items: [
    entry("l3", "invoice.paid", "u1"),
    entry("l2", "task.created", "u2"),
    entry("l1", "report.plan_saved", "u1")
  ],
  nextCursor: "cursor-1"
};
const page2 = { items: [entry("l0", "client.created", "u2")], nextCursor: null };

/** Route mock: activity-logs with optional cursor; employees list. */
function routeMock(path: string) {
  if (path.startsWith("/employees")) return Promise.resolve(employees);
  if (path.startsWith("/activity-logs")) {
    if (path.includes("cursor=cursor-1")) return Promise.resolve(page2);
    return Promise.resolve(page1);
  }
  return Promise.reject(new Error(`unmocked: ${path}`));
}

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } }
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <AuditLogPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  apiMock.mockReset();
  apiMock.mockImplementation((path: string) => routeMock(path));
});

describe("AuditLogPage", () => {
  it("lists activity newest-first with actor names and action badges", async () => {
    renderPage();
    const list = await screen.findByTestId("audit-list");
    const items = list.querySelectorAll(":scope > li");
    expect(items).toHaveLength(3);
    // scope to the row: the action select also contains these labels
    const row0 = within(items[0] as HTMLElement);
    expect(row0.getByText("invoice.paid")).toBeInTheDocument();
    expect(row0.getByText("Priya")).toBeInTheDocument();
    const row1 = within(items[1] as HTMLElement);
    expect(row1.getByText("task.created")).toBeInTheDocument();
    expect(row1.getByText("Rahul")).toBeInTheDocument();
    expect(within(items[2] as HTMLElement).getByText("report.plan_saved")).toBeInTheDocument();
    expect(screen.getByTestId("audit-load-more")).toBeInTheDocument();
  });

  it("loads older pages through the cursor without duplicates", async () => {
    renderPage();
    await screen.findByTestId("audit-list");
    fireEvent.click(screen.getByTestId("audit-load-more"));
    await waitFor(() => {
      expect(screen.getByTestId("audit-list").querySelectorAll(":scope > li")).toHaveLength(4);
    });
    expect(apiMock).toHaveBeenCalledWith(expect.stringContaining("cursor=cursor-1"));
    // the first page is still there (append, not replace)
    expect(screen.getAllByText("invoice.paid").length).toBeGreaterThan(0);
    expect(screen.getAllByText("client.created").length).toBeGreaterThan(0);
    // no more pages → button gone
    await waitFor(() =>
      expect(screen.queryByTestId("audit-load-more")).not.toBeInTheDocument()
    );
  });

  it("filters by a preset action", async () => {
    renderPage();
    await screen.findByTestId("audit-list");
    fireEvent.change(screen.getByTestId("audit-action"), {
      target: { value: "task.created" }
    });
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        expect.stringContaining("action=task.created")
      )
    );
    // fresh query (new key) → refetched from the top
    expect(await screen.findByTestId("audit-list")).toBeInTheDocument();
  });

  it("filters by a typed action", async () => {
    renderPage();
    await screen.findByTestId("audit-list");
    fireEvent.change(screen.getByTestId("audit-action-text"), {
      target: { value: "approval.requested" }
    });
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        expect.stringContaining("action=approval.requested")
      )
    );
  });

  it("filters by team member", async () => {
    renderPage();
    await screen.findByTestId("audit-list");
    fireEvent.change(screen.getByTestId("audit-actor"), { target: { value: "u2" } });
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(expect.stringContaining("actorUid=u2"))
    );
  });

  it("shows the empty state when nothing matches", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path.startsWith("/employees")) return Promise.resolve(employees);
      if (path.startsWith("/activity-logs")) return Promise.resolve({ items: [], nextCursor: null });
      return Promise.reject(new Error(`unmocked: ${path}`));
    });
    renderPage();
    expect(await screen.findByTestId("audit-empty")).toHaveTextContent(
      "No activity matches these filters yet"
    );
  });

  it("shows a retryable error on failure", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path.startsWith("/employees")) return Promise.resolve(employees);
      return Promise.reject(new Error("boom"));
    });
    renderPage();
    expect(await screen.findByRole("button", { name: "Retry" })).toBeInTheDocument();
    expect(screen.getByText(/Couldn't load the activity log/)).toBeInTheDocument();
  });
});
