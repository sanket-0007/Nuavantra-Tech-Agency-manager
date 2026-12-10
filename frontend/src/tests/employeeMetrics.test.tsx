import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import EmployeeMetricsPage from "@/features/employee/EmployeeMetricsPage";
import EmployeeClientsPage from "@/features/employee/EmployeeClientsPage";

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

let mePermissions: string[] = [];

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    me: {
      user: { uid: "emp1", email: "emp@x.com", displayName: "Eve", role: "employee" },
      agency: { id: "ag1", name: "Test Agency", status: "active" },
      permissions: mePermissions
    },
    signOut: vi.fn(),
    loadMe: vi.fn()
  })
}));

const client = {
  id: "c1",
  name: "Acme Co",
  status: "active",
  ownerId: null,
  brandKit: { logoUrl: null, colors: [], fonts: [], guidelines: "" },
  notes: "Big account",
  createdAt: "2026-12-01T00:00:00Z",
  updatedAt: "2026-12-01T00:00:00Z",
  isDeleted: false,
  liveLinks: [
    { id: "l1", label: "GA4", url: "https://analytics.google.com", kind: "ga4" },
    { id: "l2", label: "PageSpeed", url: "https://pagespeed.web.dev", kind: "pagespeed" }
  ]
};

const metricRow = {
  id: "m1",
  clientId: "c1",
  platform: "meta_ads",
  category: "ad",
  date: "2026-12-08",
  counters: { impressions: 1000, clicks: 25, spend: 5, conversions: 1,
              leads: 2, revenue: 20, sessions: 0 },
  ratios: { ctr: 2.5, cpc: 0.2, cpm: 5, cpl: 2.5, roas: 4 },
  source: "manual",
  importBatchId: null,
  createdBy: "emp1",
  createdAt: "2026-12-08T10:00:00Z"
};

function renderPage(path: string, ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

function mockApi() {
  apiMock.mockImplementation((path: string, opts?: { method?: string; body?: { dryRun?: boolean } }) => {
    if (opts?.method === "POST" && path === "/metrics/import") {
      return opts.body?.dryRun
        ? Promise.resolve({
            dryRun: true, valid: true, headers: ["date", "platform", "clicks"],
            mapping: { date: "date", platform: "platform", clicks: "clicks" },
            rowCount: 2, errorCount: 0, errors: [], warnings: [],
            sample: [], maxRows: 1000, maxBytes: 2000000
          })
        : Promise.resolve({
            dryRun: false, batchId: "b1", imported: 2, skippedDuplicates: 0
          });
    }
    if (opts?.method === "POST" && path === "/metrics") {
      return Promise.resolve({ id: "m-new", duplicate: false, ...(opts.body as object) });
    }
    if (path.startsWith("/metrics?")) {
      return Promise.resolve({ items: [metricRow], nextCursor: null });
    }
    if (path.startsWith("/clients")) {
      return Promise.resolve({ items: [client], nextCursor: null });
    }
    return Promise.resolve({});
  });
}

describe("EmployeeMetricsPage", () => {
  beforeEach(() => {
    apiMock.mockReset();
    mePermissions = [];
    mockApi();
  });

  it("requires picking a client before showing forms", async () => {
    renderPage("/employee/metrics", <EmployeeMetricsPage />);
    expect(await screen.findByTestId("em-client")).toBeInTheDocument();
    // wait for client options to load before interacting
    await screen.findByRole("option", { name: "Acme Co" });
    expect(screen.queryByTestId("employee-metric-form")).not.toBeInTheDocument();
    expect(screen.getByText(/pick a client/i)).toBeInTheDocument();
  });

  it("shows manual entry + CSV import + rows after picking a client", async () => {
    renderPage("/employee/metrics", <EmployeeMetricsPage />);
    await screen.findByRole("option", { name: "Acme Co" });
    fireEvent.change(screen.getByTestId("em-client"), { target: { value: "c1" } });
    expect(await screen.findByTestId("employee-metric-form")).toBeInTheDocument();
    expect(screen.getByTestId("employee-csv-import")).toBeInTheDocument();
    const rows = await screen.findByTestId("em-rows");
    expect(rows).toHaveTextContent("2.5%"); // server CTR
  });

  it("posts a manual metric row scoped to the picked client", async () => {
    renderPage("/employee/metrics", <EmployeeMetricsPage />);
    await screen.findByRole("option", { name: "Acme Co" });
    fireEvent.change(screen.getByTestId("em-client"), { target: { value: "c1" } });
    await screen.findByTestId("employee-metric-form");
    fireEvent.change(screen.getByTestId("em-clicks"), { target: { value: "42" } });
    fireEvent.click(screen.getByTestId("em-submit"));
    await waitFor(() => {
      const post = apiMock.mock.calls.find(
        ([p, o]) => p === "/metrics" && o?.method === "POST"
      );
      expect(post).toBeTruthy();
      expect(post![1].body.clientId).toBe("c1");
      expect(post![1].body.counters.clicks).toBe(42);
    });
  });

  it("CSV import on mobile: file → preview → commit → undo", async () => {
    renderPage("/employee/metrics", <EmployeeMetricsPage />);
    await screen.findByRole("option", { name: "Acme Co" });
    fireEvent.change(screen.getByTestId("em-client"), { target: { value: "c1" } });
    await screen.findByTestId("employee-csv-import");

    const file = new File(
      ["date,platform,clicks\n2026-12-08,meta_ads,250\n"],
      "metrics.csv",
      { type: "text/csv" }
    );
    fireEvent.change(screen.getByTestId("em-csv-file"), { target: { files: [file] } });

    const preview = await screen.findByTestId("em-csv-preview");
    expect(preview).toHaveTextContent("Ready");
    expect(preview).toHaveTextContent("2 row(s)");

    fireEvent.click(screen.getByTestId("em-csv-commit"));
    const result = await screen.findByTestId("em-csv-result");
    expect(result).toHaveTextContent("Imported 2 row(s)");

    fireEvent.click(screen.getByTestId("em-csv-undo"));
    await waitFor(() => {
      expect(apiMock).toHaveBeenCalledWith(
        "/metrics/import/b1/undo",
        expect.objectContaining({ method: "POST" })
      );
    });
  });

  it("hides the Spend column without adSpend:read", async () => {
    renderPage("/employee/metrics", <EmployeeMetricsPage />);
    await screen.findByRole("option", { name: "Acme Co" });
    fireEvent.change(screen.getByTestId("em-client"), { target: { value: "c1" } });
    const rows = await screen.findByTestId("em-rows");
    // wait for the table itself before asserting on its headers
    expect(await within(rows).findByText("CTR")).toBeInTheDocument();
    expect(within(rows).queryByText("Spend")).not.toBeInTheDocument();
  });

  it("shows the Spend column once the owner grants adSpend:read", async () => {
    mePermissions = ["adSpend:read"];
    renderPage("/employee/metrics", <EmployeeMetricsPage />);
    await screen.findByRole("option", { name: "Acme Co" });
    fireEvent.change(screen.getByTestId("em-client"), { target: { value: "c1" } });
    const rows = await screen.findByTestId("em-rows");
    expect(await within(rows).findByText("Spend")).toBeInTheDocument();
    expect(within(rows).getByText("5")).toBeInTheDocument(); // spend value
  });

  it("rejects oversized CSV before any request", async () => {
    renderPage("/employee/metrics", <EmployeeMetricsPage />);
    await screen.findByRole("option", { name: "Acme Co" });
    fireEvent.change(screen.getByTestId("em-client"), { target: { value: "c1" } });
    await screen.findByTestId("employee-csv-import");
    const callsBefore = apiMock.mock.calls.length;
    fireEvent.change(screen.getByTestId("em-csv-file"), {
      target: { files: [new File(["x".repeat(2_000_001)], "big.csv")] }
    });
    expect(await screen.findByText(/too large/i)).toBeInTheDocument();
    expect(apiMock.mock.calls.length).toBe(callsBefore);
  });
});

describe("EmployeeClientsPage live links", () => {
  beforeEach(() => {
    apiMock.mockReset();
    mockApi();
  });

  it("renders Open Live Data anchors with safe rel attributes", async () => {
    renderPage("/employee/clients", <EmployeeClientsPage />);
    const list = await screen.findByTestId("live-links-c1");
    const anchors = list.querySelectorAll("a");
    expect(anchors).toHaveLength(2);
    anchors.forEach((a) => {
      expect(a.getAttribute("target")).toBe("_blank");
      expect(a.getAttribute("rel")).toBe("noopener noreferrer");
      expect(a.getAttribute("href")).toMatch(/^https:\/\//);
    });
    expect(list).toHaveTextContent("GA4");
    expect(list).toHaveTextContent("PageSpeed");
  });
});
