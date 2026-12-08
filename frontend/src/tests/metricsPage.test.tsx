import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import MetricsPage from "@/features/admin/MetricsPage";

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

// recharts renders zero-size SVGs in jsdom — stub the charts to plain divs
vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children?: unknown }) => (
    <div data-testid="chart-stub">{children as never}</div>
  ),
  LineChart: () => <div />,
  BarChart: () => <div />,
  Line: () => <div />,
  Bar: () => <div />,
  XAxis: () => <div />,
  YAxis: () => <div />,
  CartesianGrid: () => <div />,
  Tooltip: () => <div />,
  Legend: () => <div />
}));

const sampleRow = {
  id: "met-1",
  clientId: "c1",
  platform: "meta_ads",
  category: "ad",
  date: "2026-12-01",
  counters: {
    impressions: 10000, clicks: 250, spend: 50, conversions: 5,
    leads: 10, revenue: 200, sessions: 0
  },
  ratios: { ctr: 2.5, cpc: 0.2, cpm: 5, cpl: 5, roas: 4 },
  source: "csv",
  importBatchId: null,
  createdBy: "admin1",
  createdAt: "2026-12-01T00:00:00Z"
};

const aggregate = {
  trend: [
    { period: "2026-12-01", clicks: 250, impressions: 10000, spend: 50, ctr: 2.5 },
    { period: "2026-12-02", clicks: 300, impressions: 12000, spend: 60, ctr: 2.5 }
  ],
  byPlatform: [
    { platform: "meta_ads", spend: 50, revenue: 200 },
    { platform: "google_ads", spend: 40, revenue: 0 }
  ],
  monthOverMonth: [
    { month: "2026-11", totals: { clicks: 100, spend: 20, revenue: 60 } },
    {
      month: "2026-12",
      totals: { clicks: 250, spend: 50, revenue: 200 },
      momChangePct: { clicks: 150, spend: 150, revenue: 233.3 }
    }
  ],
  rowsScanned: 2
};

const previewOk = {
  dryRun: true,
  valid: true,
  headers: ["date", "platform", "clientId", "clicks"],
  mapping: { date: "date", platform: "platform", clientId: "clientId", clicks: "clicks" },
  rowCount: 2,
  errorCount: 0,
  errors: [],
  warnings: ["Ignored derived column 'ctr' — CTR is calculated server-side."],
  sample: [
    { line: 2, date: "2026-12-01", platform: "meta_ads", clientId: "c1", clicks: 250 }
  ],
  maxRows: 1000,
  maxBytes: 2000000
};

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/admin/metrics"]}>
        <MetricsPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

function baseMocks() {
  apiMock.mockImplementation((path: string) => {
    if (path.startsWith("/metrics/aggregate")) return Promise.resolve(aggregate);
    if (path.startsWith("/metrics?")) {
      return Promise.resolve({ items: [sampleRow], nextCursor: null });
    }
    if (path.startsWith("/clients")) {
      return Promise.resolve({
        items: [
          {
            id: "c1", name: "Acme Co", status: "active", ownerId: null,
            brandKit: { logoUrl: null, colors: [], fonts: [], guidelines: "" },
            notes: "", createdAt: "2026-12-01T00:00:00Z",
            updatedAt: "2026-12-01T00:00:00Z", isDeleted: false
          }
        ],
        nextCursor: null
      });
    }
    return Promise.resolve({});
  });
}

describe("MetricsPage", () => {
  beforeEach(() => {
    apiMock.mockReset();
    baseMocks();
  });

  it("lists rows with server-calculated ratios", async () => {
    renderPage();
    expect(await screen.findByTestId("metrics-table")).toBeInTheDocument();
    const rows = screen.getAllByTestId("metric-row");
    expect(rows).toHaveLength(1);
    expect(rows[0]).toHaveTextContent("2.5%"); // CTR from server
    expect(rows[0]).toHaveTextContent("Acme Co");
  });

  it("shows trend, platform and MoM aggregates", async () => {
    renderPage();
    expect(await screen.findByTestId("trend-chart")).toBeInTheDocument();
    expect(screen.getByTestId("platform-chart")).toBeInTheDocument();
    const mom = screen.getByTestId("mom-table");
    expect(mom).toHaveTextContent("2026-12");
    expect(mom).toHaveTextContent("+150% clicks");
  });

  it("filters rows by client and platform", async () => {
    renderPage();
    await screen.findByTestId("metrics-table");
    fireEvent.change(screen.getByTestId("filter-client"), { target: { value: "c1" } });
    fireEvent.change(screen.getByTestId("filter-platform"), { target: { value: "meta_ads" } });
    await waitFor(() => {
      const combined = apiMock.mock.calls.find(
        ([p]) =>
          typeof p === "string" &&
          p.startsWith("/metrics?") &&
          p.includes("clientId=c1") &&
          p.includes("platform=meta_ads")
      );
      expect(combined).toBeTruthy();
    });
  });

  it("CSV import: file → preview → commit → undo", async () => {
    apiMock.mockImplementation((path: string, opts?: { method?: string; body?: string }) => {
      if (opts?.method === "POST" && path === "/metrics/import") {
        const body = (opts.body ?? {}) as { dryRun?: boolean };
        return body.dryRun
          ? Promise.resolve(previewOk)
          : Promise.resolve({
              dryRun: false,
              batchId: "batch-99",
              imported: 2,
              skippedDuplicates: 0,
              warnings: previewOk.warnings,
              headers: previewOk.headers,
              mapping: previewOk.mapping,
              rowCount: 2
            });
      }
      if (opts?.method === "POST" && path === "/metrics/import/batch-99/undo") {
        return Promise.resolve({ deleted: 2, batchId: "batch-99" });
      }
      return baseMocksFor(path);
    });

    renderPage();
    await screen.findByTestId("csv-import-panel");

    const file = new File(
      ["date,platform,clientId,clicks\n2026-12-01,meta_ads,c1,250\n"],
      "metrics.csv",
      { type: "text/csv" }
    );
    const input = screen.getByTestId("csv-file-input") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [file] } });

    const preview = await screen.findByTestId("csv-preview");
    expect(preview).toHaveTextContent("Ready to import");
    expect(preview).toHaveTextContent("2 row(s), 0 error(s)");
    expect(preview).toHaveTextContent("date ← date");
    expect(preview).toHaveTextContent("CTR is calculated server-side");

    fireEvent.click(screen.getByTestId("csv-commit"));
    const result = await screen.findByTestId("csv-result");
    expect(result).toHaveTextContent("Imported 2 row(s)");

    fireEvent.click(screen.getByTestId("csv-undo"));
    await waitFor(() => {
      expect(
        apiMock.mock.calls.some(
          ([p, opts]) =>
            p === "/metrics/import/batch-99/undo" && opts?.method === "POST"
        )
      ).toBe(true);
    });
  });

  it("CSV import: oversized file is rejected before any request", async () => {
    renderPage();
    await screen.findByTestId("csv-import-panel");
    const callsBefore = apiMock.mock.calls.length;
    const big = new File(["x".repeat(2_000_001)], "big.csv", { type: "text/csv" });
    fireEvent.change(screen.getByTestId("csv-file-input"), {
      target: { files: [big] }
    });
    expect(await screen.findByText(/too large/i)).toBeInTheDocument();
    expect(apiMock.mock.calls.length).toBe(callsBefore); // no network call
  });

  it("CSV preview with errors blocks the commit button", async () => {
    apiMock.mockImplementation((path: string, opts?: { method?: string; body?: string }) => {
      if (opts?.method === "POST" && path === "/metrics/import") {
        return Promise.resolve({
          ...previewOk,
          valid: false,
          rowCount: 0,
          errorCount: 1,
          errors: ["Line 2: invalid date '2026-13-40' — expected YYYY-MM-DD"],
          sample: []
        });
      }
      return baseMocksFor(path);
    });
    renderPage();
    await screen.findByTestId("csv-import-panel");
    fireEvent.change(screen.getByTestId("csv-file-input"), {
      target: {
        files: [new File(["date\n2026-13-40"], "bad.csv", { type: "text/csv" })]
      }
    });
    const preview = await screen.findByTestId("csv-preview");
    expect(preview).toHaveTextContent("Needs fixes");
    expect(preview).toHaveTextContent("invalid date");
    expect(screen.getByTestId("csv-commit")).toBeDisabled();
  });

  it("manual entry posts counters", async () => {
    renderPage();
    await screen.findByTestId("metrics-table");
    fireEvent.click(screen.getByTestId("toggle-manual-entry"));
    const form = await screen.findByTestId("manual-entry-form");
    expect(form).toBeInTheDocument();

    fireEvent.change(screen.getByTestId("metric-client"), { target: { value: "c1" } });
    fireEvent.change(screen.getByTestId("metric-clicks"), { target: { value: "42" } });
    fireEvent.click(screen.getByTestId("metric-submit"));
    await waitFor(() => {
      const post = apiMock.mock.calls.find(
        ([p, opts]) => p === "/metrics" && opts?.method === "POST"
      );
      expect(post).toBeTruthy();
      expect(post![1].body.clientId).toBe("c1");
      expect(post![1].body.counters.clicks).toBe(42);
      expect(post![1].body.counters.spend).toBe(0);
    });
  });

  it("export link points at the export endpoint with filters", async () => {
    renderPage();
    await screen.findByTestId("metrics-table");
    fireEvent.change(screen.getByTestId("filter-client"), { target: { value: "c1" } });
    await waitFor(() => {
      const link = screen.getByTestId("export-csv") as HTMLAnchorElement;
      expect(link.getAttribute("href")).toContain("/api/v1/metrics/export?");
      expect(link.getAttribute("href")).toContain("clientId=c1");
    });
  });
});

function baseMocksFor(path: string) {
  if (path.startsWith("/metrics/aggregate")) return Promise.resolve(aggregate);
  if (path.startsWith("/metrics?")) {
    return Promise.resolve({ items: [sampleRow], nextCursor: null });
  }
  if (path.startsWith("/clients")) {
    return Promise.resolve({
      items: [
        {
          id: "c1", name: "Acme Co", status: "active", ownerId: null,
          brandKit: { logoUrl: null, colors: [], fonts: [], guidelines: "" },
          notes: "", createdAt: "2026-12-01T00:00:00Z",
          updatedAt: "2026-12-01T00:00:00Z", isDeleted: false
        }
      ],
      nextCursor: null
    });
  }
  return Promise.resolve({});
}
