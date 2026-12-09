import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import AdminReportsPage from "@/features/admin/AdminReportsPage";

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

const monthly = {
  clientId: "c1",
  clientName: "Acme Co",
  month: "2026-12",
  dateFrom: "2026-12-01",
  dateTo: "2026-12-31",
  sections: {
    ads: { impressions: 1500, clicks: 80, spend: 40, conversions: 0, leads: 5, revenue: 0, sessions: 0 },
    website: { impressions: 0, clicks: 120, spend: 0, conversions: 0, leads: 0, revenue: 0, sessions: 400 },
    seo: { impressions: 0, clicks: 0, spend: 0, conversions: 0, leads: 0, revenue: 0, sessions: 0 },
    social: { impressions: 0, clicks: 0, spend: 0, conversions: 0, leads: 0, revenue: 0, sessions: 0 }
  },
  deliverables: [
    { id: "t1", title: "Hero banner", completedAt: "2026-12-05", assigneeUid: "u1" }
  ],
  plan: "Launch retargeting.",
  generatedAt: "2026-12-08T12:00:00Z"
};

const weekly = {
  weekOf: "2026-12-07",
  weekEnd: "2026-12-13",
  generatedAt: "2026-12-08T12:00:00Z",
  did: [{ uid: "u1", name: "Priya", tasks: [{ id: "t1", title: "Shipped homepage" }] }],
  inProgress: [{ uid: "u1", name: "Priya", tasks: [{ id: "t2", title: "Landing copy" }] }],
  pending: [{ uid: "u2", name: "Rahul", tasks: [{ id: "t3", title: "Old logo" }] }],
  overdue: [{ id: "t3", title: "Old logo", dueDate: "2026-12-01", priority: "urgent" }],
  next: [{ id: "t3", title: "Old logo", dueDate: "2026-12-01", priority: "urgent" }],
  timeLogged: [{ uid: "u1", name: "Priya", hours: 6.5 }]
};

const clients = { items: [{ id: "c1", name: "Acme Co" }], nextCursor: null };
const dailyList = { items: [], nextCursor: null };

function routeMock(path: string) {
  if (path.startsWith("/clients")) return Promise.resolve(clients);
  if (path.startsWith("/daily-reports")) return Promise.resolve(dailyList);
  if (path.startsWith("/time-entries")) return Promise.resolve({ items: [], nextCursor: null });
  if (path.startsWith("/employees")) return Promise.resolve({ items: [], nextCursor: null });
  if (path.startsWith("/reports/monthly")) return Promise.resolve(monthly);
  if (path.startsWith("/reports/weekly")) return Promise.resolve(weekly);
  return Promise.reject(new Error(`unmocked: ${path}`));
}

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } }
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <AdminReportsPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  apiMock.mockReset();
  apiMock.mockImplementation((path: string) => routeMock(path));
});

describe("AdminReportsPage — client monthly report tab", () => {
  it("renders assembled sections, deliverables and plan", async () => {
    renderPage();
    fireEvent.click(await screen.findByRole("tab", { name: /client report/i }));
    const tab = await screen.findByTestId("monthly-tab");
    await screen.findByTestId("report-sections");

    expect(tab).toHaveTextContent("Acme Co — 2026-12");
    expect(screen.getByText("Ads")).toBeInTheDocument();
    expect(screen.getByText("Impressions")).toBeInTheDocument();
    expect(screen.getByText("1,500")).toBeInTheDocument();
    expect(screen.getByText("$40.00")).toBeInTheDocument();
    expect(screen.getByText("Website")).toBeInTheDocument();
    expect(screen.getByText("Hero banner")).toBeInTheDocument();
    expect(screen.getByTestId("plan-input")).toHaveValue("Launch retargeting.");
    expect(apiMock).toHaveBeenCalledWith(
      expect.stringContaining("/reports/monthly?clientId=c1&month=")
    );
  });

  it("saves an edited plan through PATCH", async () => {
    renderPage();
    fireEvent.click(await screen.findByRole("tab", { name: /client report/i }));
    const input = await screen.findByTestId("plan-input");
    fireEvent.change(input, { target: { value: "New plan for Q1." } });
    fireEvent.click(screen.getByTestId("save-plan"));
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/reports/monthly/plan",
        expect.objectContaining({
          method: "PATCH",
          body: expect.objectContaining({ clientId: "c1", plan: "New plan for Q1." })
        })
      )
    );
    expect(await screen.findByTestId("plan-saved")).toBeInTheDocument();
  });

  it("offers Save as PDF (print) and CSV export", async () => {
    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {});
    const createObjectURL = vi.fn(() => "blob:x");
    vi.stubGlobal("URL", { ...URL, createObjectURL, revokeObjectURL: vi.fn() });

    renderPage();
    fireEvent.click(await screen.findByRole("tab", { name: /client report/i }));
    await screen.findByTestId("report-sections");

    fireEvent.click(screen.getByTestId("save-pdf"));
    expect(printSpy).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByTestId("export-csv-monthly"));
    expect(createObjectURL).toHaveBeenCalledTimes(1);

    printSpy.mockRestore();
    vi.unstubAllGlobals();
  });

  it("shows an empty state when there are no clients", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path.startsWith("/clients")) return Promise.resolve({ items: [], nextCursor: null });
      return routeMock(path);
    });
    renderPage();
    fireEvent.click(await screen.findByRole("tab", { name: /client report/i }));
    expect(await screen.findByTestId("monthly-empty")).toHaveTextContent("No clients yet");
  });
});

describe("AdminReportsPage — weekly summary tab", () => {
  it("renders did / in progress / pending / overdue / next / time", async () => {
    renderPage();
    fireEvent.click(await screen.findByRole("tab", { name: /weekly summary/i }));
    const tab = await screen.findByTestId("weekly-tab");

    expect(tab).toHaveTextContent("Week of 2026-12-07 → 2026-12-13");
    expect(screen.getByTestId("week-did")).toHaveTextContent("Shipped homepage");
    expect(screen.getByTestId("week-wip")).toHaveTextContent("Landing copy");
    expect(screen.getByTestId("week-pending")).toHaveTextContent("Old logo");
    expect(screen.getByTestId("week-overdue")).toHaveTextContent("Old logo");
    expect(screen.getByTestId("week-next")).toHaveTextContent("urgent");
    expect(screen.getByTestId("week-time")).toHaveTextContent("Priya");
    expect(screen.getByTestId("week-time")).toHaveTextContent("6.5h");
  });

  it("exports the summary as CSV", async () => {
    const createObjectURL = vi.fn(() => "blob:x");
    vi.stubGlobal("URL", { ...URL, createObjectURL, revokeObjectURL: vi.fn() });
    renderPage();
    fireEvent.click(await screen.findByRole("tab", { name: /weekly summary/i }));
    await screen.findByTestId("weekly-tab");
    fireEvent.click(screen.getByTestId("export-csv-weekly"));
    expect(createObjectURL).toHaveBeenCalledTimes(1);
    vi.unstubAllGlobals();
  });
});
