import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import SuperAdminHome from "@/features/superadmin/SuperAdminHome";
import AgenciesPage from "@/features/superadmin/AgenciesPage";
import UsersPage from "@/features/superadmin/UsersPage";
import AnnouncementsPage from "@/features/superadmin/AnnouncementsPage";
import AgencyDetailPage from "@/features/superadmin/AgencyDetailPage";
import { PlatformNotices } from "@/components/shell/PlatformNotices";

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

vi.mock("@/lib/firebase", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/firebase")>();
  return {
    ...actual,
    getFirebaseAuth: () => ({ currentUser: { email: "root@nuavantra.tech" } })
  };
});

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    me: {
      user: { uid: "root1", email: "root@nuavantra.tech", displayName: "Root", role: "superAdmin" },
      agency: null,
      mfaEnabled: true,
      mfaRequired: false
    },
    signOut: vi.fn(),
    loadMe: vi.fn(),
    challengeMfa: vi.fn()
  })
}));

function makeClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } }
  });
}

function renderWith(ui: React.ReactElement, route = "/") {
  return render(
    <QueryClientProvider client={makeClient()}>
      <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

const dashboard = {
  agencies: { active: 2, pending: 1, suspended: 0, deleted: 0, total: 3 },
  signupsPerWeek: [
    { weekOf: "2026-11-24", count: 1 },
    { weekOf: "2026-12-01", count: 2 }
  ],
  users: { total: 10, disabled: 1 },
  clientsTotal: 7,
  tasksTotal: 13,
  usage: {
    date: "2026-12-09",
    estimatedReads: 41000,
    estimatedWrites: 9000,
    apiRequests: 1200,
    activeAgencies: 2,
    storageBytesEstimate: 0,
    hasData: true
  },
  freePlanLimits: { readsPerDay: 50000, writesPerDay: 20000 },
  usageWarnings: [
    {
      level: "warning",
      code: "FREE_QUOTA_NEAR_LIMIT",
      message: "Estimated usage is at 82% of the daily free-plan limit."
    }
  ],
  generatedAt: "2026-12-09T10:00:00Z"
};

const agency = {
  id: "ag1",
  name: "Zebra Ads",
  status: "active",
  plan: "free",
  ownerId: "own1",
  ownerEmail: "own@zebra.test",
  employeeCount: 4,
  clientCount: 6,
  createdAt: "2026-11-01T00:00:00Z",
  lastActivityAt: "2026-12-08T00:00:00Z",
  internalNotes: "priority account",
  suspensionReason: null,
  maxEmployees: 5,
  maxClients: 10
};

beforeEach(() => {
  apiMock.mockReset();
});

describe("SuperAdminHome dashboard", () => {
  it("renders counts, usage warnings and links to sections", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path.startsWith("/platform/dashboard")) return Promise.resolve(dashboard);
      if (path.startsWith("/platform/agencies")) {
        return Promise.resolve({ items: [], nextCursor: null });
      }
      if (path.startsWith("/platform/audit-logs")) return Promise.resolve({ items: [], nextCursor: null });
      return Promise.resolve({});
    });

    renderWith(<SuperAdminHome />);

    expect(await screen.findByText("Platform dashboard")).toBeInTheDocument();
    expect(await screen.findByText("Active agencies")).toBeInTheDocument();
    expect(screen.getByText("Pending approvals")).toBeInTheDocument();
    // usage warning surfaces as an alert
    expect(await screen.findByText(/82% of the daily free-plan limit/)).toBeInTheDocument();
    // reads/writes shown against free-plan limits
    expect(await screen.findByText("41,000")).toBeInTheDocument();
    expect(screen.getByText("13")).toBeInTheDocument(); // tasks total
  });
});

describe("AgenciesPage", () => {
  it("searches agencies and approves a pending one", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path.includes("/approve")) {
        return Promise.resolve({ ...agency, status: "active" });
      }
      if (path.startsWith("/platform/agencies")) {
        if (path.includes("q=zebra")) {
          return Promise.resolve({ items: [agency], nextCursor: null });
        }
        return Promise.resolve({
          items: [{ ...agency, id: "agP", name: "Pending Co", status: "pending" }],
          nextCursor: null
        });
      }
      return Promise.resolve({});
    });

    renderWith(<AgenciesPage />, "/nuavantra-admin/agencies");

    expect(await screen.findByText("Pending Co")).toBeInTheDocument();

    fireEvent.change(screen.getByTestId("agency-search"), { target: { value: "zebra" } });
    fireEvent.submit(screen.getByTestId("agency-search").closest("form")!);

    expect(await screen.findByText("Zebra Ads")).toBeInTheDocument();
    const searchCall = apiMock.mock.calls.find(([p]) => String(p).includes("q=zebra"));
    expect(searchCall).toBeTruthy();

    // approve flow on the pending row (back on the unfiltered list)
    fireEvent.change(screen.getByTestId("agency-search"), { target: { value: "" } });
    fireEvent.submit(screen.getByTestId("agency-search").closest("form")!);
    const approveBtn = await screen.findByRole("button", { name: "Approve" });
    fireEvent.click(approveBtn);
    await waitFor(() => {
      const call = apiMock.mock.calls.find(([p]) => String(p).includes("/approve"));
      expect(call).toBeTruthy();
    });
  });
});

describe("UsersPage", () => {
  it("disables a user via the platform endpoint", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path.includes("/disable")) return Promise.resolve({ uid: "emp1", disabled: true });
      if (path.startsWith("/platform/users")) {
        return Promise.resolve({
          items: [
            {
              uid: "emp1",
              email: "worker@zebra.test",
              displayName: "Worker",
              role: "employee",
              agencyId: "ag1",
              agencyName: "Zebra Ads",
              disabled: false,
              createdAt: "2026-11-02T00:00:00Z"
            }
          ],
          nextCursor: null
        });
      }
      return Promise.resolve({});
    });

    renderWith(<UsersPage />, "/nuavantra-admin/users");

    const disableBtn = await screen.findByRole("button", { name: "Disable" });
    fireEvent.click(disableBtn);

    await waitFor(() => {
      const call = apiMock.mock.calls.find(([p]) => String(p).includes("/disable"));
      expect(call).toBeTruthy();
      expect((call![1] as { body: unknown }).body).toEqual({ disabled: true });
    });
  });
});

describe("AnnouncementsPage", () => {
  it("publishes a new announcement", async () => {
    apiMock.mockImplementation((path: string, opts?: { method?: string; body?: unknown }) => {
      if (opts?.method === "POST" && path.startsWith("/platform/announcements")) {
        return Promise.resolve({ id: "ann1", ...(opts.body as object) });
      }
      if (path.startsWith("/platform/announcements")) {
        return Promise.resolve({ items: [], nextCursor: null });
      }
      return Promise.resolve({});
    });

    renderWith(<AnnouncementsPage />, "/nuavantra-admin/announcements");

    fireEvent.change(await screen.findByTestId("ann-title"), {
      target: { value: "Scheduled maintenance" }
    });
    fireEvent.change(screen.getByTestId("ann-body"), {
      target: { value: "Sunday 02:00-04:00 UTC." }
    });
    fireEvent.click(screen.getByRole("button", { name: "Publish" }));

    await waitFor(() => {
      const call = apiMock.mock.calls.find(
        ([p, o]) => (o as { method?: string })?.method === "POST" && String(p).startsWith("/platform/announcements")
      );
      expect(call).toBeTruthy();
      expect((call![1] as { body: { title: string } }).body.title).toBe("Scheduled maintenance");
    });
  });
});

describe("AgencyDetailPage", () => {
  it("loads the agency and saves limits", async () => {
    apiMock.mockImplementation((path: string, opts?: { method?: string; body?: unknown }) => {
      if (opts?.method === "PATCH" && path.includes("/limits")) {
        return Promise.resolve({ ...agency, ...(opts.body as object) });
      }
      if (path.startsWith("/platform/agencies/ag1")) return Promise.resolve(agency);
      return Promise.resolve({});
    });

    renderWith(
      <Routes>
        <Route path="/nuavantra-admin/agencies/:agencyId" element={<AgencyDetailPage />} />
      </Routes>,
      "/nuavantra-admin/agencies/ag1"
    );

    expect(await screen.findByText("Zebra Ads")).toBeInTheDocument();
    expect(screen.getByText("own@zebra.test")).toBeInTheDocument();
    expect(screen.getByTestId("internal-notes")).toHaveValue("priority account");

    fireEvent.change(screen.getByTestId("max-clients"), { target: { value: "42" } });
    fireEvent.click(screen.getByRole("button", { name: "Save limits" }));

    await waitFor(() => {
      const call = apiMock.mock.calls.find(
        ([p, o]) => (o as { method?: string })?.method === "PATCH" && String(p).includes("/limits")
      );
      expect(call).toBeTruthy();
      expect((call![1] as { body: { maxClients: number } }).body.maxClients).toBe(42);
    });
  });
});

describe("PlatformNotices", () => {
  it("shows the maintenance banner and announcements, dismissible", async () => {
    apiMock.mockResolvedValue({
      items: [
        { id: "a1", title: "New feature", body: "Kanban swipe is live.", createdAt: "2026-12-01T00:00:00Z" }
      ],
      maintenance: { enabled: true, message: "Sunday maintenance window." }
    });

    const { container } = renderWith(<PlatformNotices />);

    expect(await screen.findByText(/Sunday maintenance window/)).toBeInTheDocument();
    expect(await screen.findByText("Kanban swipe is live.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Dismiss announcement/ }));
    await waitFor(() => {
      expect(screen.queryByText("Kanban swipe is live.")).not.toBeInTheDocument();
    });
    // maintenance notice stays until the platform turns it off
    expect(container.textContent).toContain("Sunday maintenance window");
  });

  it("renders nothing when the request fails", async () => {
    apiMock.mockRejectedValue(new Error("offline"));
    const { container } = renderWith(<PlatformNotices />);
    await waitFor(() => {
      expect(container.querySelector("[data-testid='platform-notices']")).toBeNull();
    });
  });
});
