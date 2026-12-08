import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import ApprovalsPage from "@/features/admin/ApprovalsPage";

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

const pendingApproval = {
  id: "ap1",
  taskId: null,
  clientId: "c1",
  title: "Homepage design v2",
  channel: "email",
  response: "pending",
  feedback: "",
  sentAt: "2026-12-01T00:00:00Z",
  respondedAt: null,
  createdBy: "admin1",
  createdAt: "2026-12-01T00:00:00Z",
  daysWaiting: 5,
  turnaroundDays: null
};

const approvedApproval = {
  ...pendingApproval,
  id: "ap2",
  title: "Logo pack",
  response: "approved",
  feedback: "Ship it!",
  respondedAt: "2026-12-04T00:00:00Z",
  turnaroundDays: 3
};

const stats = {
  total: 2,
  byResponse: { pending: 1, approved: 1, changes_requested: 0, no_response: 0 },
  avgTurnaroundDays: 3,
  maxTurnaroundDays: 3,
  pendingCount: 1,
  longestPendingDays: 5,
  pendingOver3Days: 1
};

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/admin/approvals"]}>
        <ApprovalsPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("ApprovalsPage", () => {
  beforeEach(() => {
    apiMock.mockReset();
    apiMock.mockImplementation((path: string) => {
      if (path.startsWith("/approvals/stats")) return Promise.resolve(stats);
      if (path.startsWith("/approvals")) {
        return Promise.resolve({ items: [pendingApproval, approvedApproval], nextCursor: null });
      }
      if (path.startsWith("/clients")) {
        return Promise.resolve({
          items: [
            {
              id: "c1",
              name: "Acme Co",
              status: "active",
              ownerId: null,
              brandKit: { logoUrl: null, colors: [], fonts: [], guidelines: "" },
              notes: "",
              createdAt: "2026-12-01T00:00:00Z",
              updatedAt: "2026-12-01T00:00:00Z",
              isDeleted: false
            }
          ],
          nextCursor: null
        });
      }
      if (path.startsWith("/tasks")) return Promise.resolve({ items: [], nextCursor: null });
      return Promise.resolve({});
    });
  });

  it("lists approvals with days waiting and turnaround", async () => {
    renderPage();
    expect(await screen.findByTestId("approval-list")).toBeInTheDocument();
    const rows = screen.getAllByTestId("approval-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveAttribute("data-response", "pending");
    expect(screen.getByText("5d waiting")).toBeInTheDocument();
    expect(screen.getByText("3d turnaround")).toBeInTheDocument();
    expect(screen.getAllByText(/Acme Co/).length).toBeGreaterThan(0);
  });

  it("shows stats cards", async () => {
    renderPage();
    const statsEl = await screen.findByTestId("approval-stats");
    expect(statsEl).toHaveTextContent("Waiting > 3 days");
    expect(statsEl).toHaveTextContent("3d");
  });

  it("filters by response via query", async () => {
    renderPage();
    await screen.findByTestId("approval-list");
    fireEvent.click(screen.getByTestId("filter-approved"));
    await waitFor(() => {
      const filtered = apiMock.mock.calls.filter(
        ([p]) => typeof p === "string" && p.includes("response=approved")
      );
      expect(filtered.length).toBeGreaterThan(0);
    });
  });

  it("copies the reminder message from the server", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    apiMock.mockImplementation((path: string) => {
      if (path === "/approvals/ap1/reminder") {
        return Promise.resolve({ id: "ap1", message: "Hi Acme Co, gentle nudge…", daysWaiting: 5 });
      }
      return Promise.resolve({ items: [pendingApproval], nextCursor: null, total: 1 });
    });
    renderPage();
    fireEvent.click(await screen.findByTestId("copy-reminder-ap1"));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("Hi Acme Co, gentle nudge…"));
    expect(await screen.findByText("Copied!")).toBeInTheDocument();
  });

  it("records a response (approved) through PATCH", async () => {
    renderPage();
    await screen.findByTestId("approval-list");
    fireEvent.click(screen.getByTestId("respond-approved-ap1"));
    await waitFor(() => {
      const patch = apiMock.mock.calls.find(
        ([p, opts]) => p === "/approvals/ap1" && opts?.method === "PATCH"
      );
      expect(patch).toBeTruthy();
      expect(patch![1].body).toEqual({ response: "approved", feedback: "" });
    });
  });

  it("opens the log form and posts a new approval", async () => {
    renderPage();
    await screen.findByTestId("approval-list");
    fireEvent.click(screen.getByTestId("toggle-log-form"));
    const form = await screen.findByTestId("log-approval-form");
    expect(form).toBeInTheDocument();

    fireEvent.change(screen.getByTestId("approval-title"), {
      target: { value: "Q4 campaign deck" }
    });
    fireEvent.change(screen.getByTestId("approval-client"), {
      target: { value: "c1" }
    });
    fireEvent.click(screen.getByTestId("approval-submit"));
    await waitFor(() => {
      const post = apiMock.mock.calls.find(
        ([p, opts]) => p === "/approvals" && opts?.method === "POST"
      );
      expect(post).toBeTruthy();
      expect(post![1].body.title).toBe("Q4 campaign deck");
      expect(post![1].body.clientId).toBe("c1");
      expect(post![1].body.channel).toBe("email");
    });
  });

  it("renders empty state when nothing is logged", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path.startsWith("/approvals/stats")) {
        return Promise.resolve({ ...stats, total: 0, pendingCount: 0, longestPendingDays: 0, pendingOver3Days: 0, avgTurnaroundDays: null, maxTurnaroundDays: null, byResponse: { pending: 0, approved: 0, changes_requested: 0, no_response: 0 } });
      }
      if (path.startsWith("/approvals")) return Promise.resolve({ items: [], nextCursor: null });
      if (path.startsWith("/clients") || path.startsWith("/tasks")) {
        return Promise.resolve({ items: [], nextCursor: null });
      }
      return Promise.resolve({});
    });
    renderPage();
    expect(await screen.findByText("Nothing logged yet")).toBeInTheDocument();
    expect(screen.getByText("Log first approval")).toBeInTheDocument();
  });
});
