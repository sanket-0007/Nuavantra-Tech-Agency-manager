import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import FinancePage from "@/features/admin/FinancePage";
import { ApiError } from "@/lib/api";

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

const clients = {
  items: [
    { id: "c1", name: "Acme Co" },
    { id: "c2", name: "Beta LLP" }
  ],
  nextCursor: null
};

const invoices = {
  items: [
    {
      id: "inv1",
      clientId: "c1",
      amount: 1500,
      issueDate: "2026-12-01",
      dueDate: "2026-12-31",
      status: "sent",
      storedStatus: "sent",
      notes: "December",
      paidAt: null,
      createdAt: "2026-12-01T00:00:00Z",
      updatedAt: "2026-12-01T00:00:00Z"
    },
    {
      id: "inv2",
      clientId: "c2",
      amount: 900,
      issueDate: "2026-11-01",
      dueDate: "2026-11-15",
      status: "overdue",
      storedStatus: "sent",
      notes: "",
      paidAt: null,
      createdAt: "2026-11-01T00:00:00Z",
      updatedAt: "2026-11-01T00:00:00Z"
    },
    {
      id: "inv3",
      clientId: "c1",
      amount: 400,
      issueDate: "2026-10-01",
      dueDate: "2026-10-31",
      status: "paid",
      storedStatus: "paid",
      notes: "",
      paidAt: "2026-10-30T00:00:00Z",
      createdAt: "2026-10-01T00:00:00Z",
      updatedAt: "2026-10-30T00:00:00Z"
    }
  ],
  nextCursor: null
};

const reminders = {
  items: [
    {
      ...invoices.items[1],
      clientName: "Beta LLP",
      kind: "overdue",
      message: "Hi Beta LLP, a quick reminder that invoice for $900.00 was due on 2026-11-15."
    }
  ]
};

const profitability = {
  month: "2026-12",
  dateFrom: "2026-12-01",
  dateTo: "2026-12-31",
  clients: [
    {
      clientId: "c1",
      name: "Acme Co",
      status: "active",
      retainerMonthly: 1000,
      hours: 4,
      cost: 200,
      profit: 800,
      marginPct: 80
    }
  ],
  totals: { retainer: 1000, cost: 200, profit: 800, marginPct: 80 }
};

const retainers = {
  items: [
    { clientId: "c1", name: "Acme Co", status: "active", retainerMonthly: 1000 },
    { clientId: "c2", name: "Beta LLP", status: "active", retainerMonthly: 0 }
  ]
};

function routeMock(path: string, options: { method?: string; body?: unknown } = {}) {
  const method = options.method ?? "GET";
  if (path.startsWith("/clients")) return Promise.resolve(clients);
  if (path.startsWith("/finance/invoices") && method === "GET")
    return Promise.resolve(invoices);
  if (path.startsWith("/finance/invoices") && method === "POST")
    return Promise.resolve({ ...invoices.items[0], id: "new", ...(options.body as object) });
  if (path.startsWith("/finance/invoices") && method === "PATCH")
    return Promise.resolve({ ...invoices.items[0], ...(options.body as object) });
  if (path.startsWith("/finance/invoices") && method === "DELETE")
    return Promise.resolve(null);
  if (path.startsWith("/finance/reminders")) return Promise.resolve(reminders);
  if (path.startsWith("/finance/profitability")) return Promise.resolve(profitability);
  if (path.startsWith("/finance/retainers") && method === "GET")
    return Promise.resolve(retainers);
  if (path.startsWith("/finance/clients/") && method === "PATCH")
    return Promise.resolve({ clientId: "c1", retainerMonthly: 1200 });
  return Promise.reject(new Error(`unmocked: ${method} ${path}`));
}

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } }
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <FinancePage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  apiMock.mockReset();
  apiMock.mockImplementation((path: string, options?: { method?: string; body?: unknown }) =>
    routeMock(path, options)
  );
});

describe("FinancePage", () => {
  it("lists invoices with client names, statuses and amounts", async () => {
    renderPage();
    const tab = await screen.findByTestId("invoices-tab");
    expect(tab).toHaveTextContent("Acme Co");
    expect(tab).toHaveTextContent("Beta LLP");
    expect(tab).toHaveTextContent("$1,500.00");
    expect(tab).toHaveTextContent("overdue");
    expect(screen.getByText("sent (1)")).toBeInTheDocument();
    expect(screen.getByText("overdue (1)")).toBeInTheDocument();
    expect(screen.getByText("paid (1)")).toBeInTheDocument();
  });

  it("filters by status chips", async () => {
    renderPage();
    await screen.findByTestId("invoices-tab");
    fireEvent.click(screen.getByRole("button", { name: /^paid/ }));
    const rows = screen.getAllByTestId("invoice-row");
    expect(rows).toHaveLength(1);
    expect(rows[0]).toHaveTextContent("Acme Co");
  });

  it("creates a draft invoice through the form", async () => {
    renderPage();
    await screen.findByTestId("invoices-tab");
    fireEvent.click(screen.getByRole("button", { name: /new invoice/i }));
    const form = await screen.findByTestId("invoice-form");
    fireEvent.change(screen.getByLabelText("Amount (USD)"), { target: { value: "750" } });
    fireEvent.change(screen.getByLabelText("Due date"), {
      target: { value: "2027-01-15" }
    });
    fireEvent.submit(form);
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/finance/invoices",
        expect.objectContaining({ method: "POST" })
      )
    );
    const body = apiMock.mock.calls.find(
      ([p, o]) => p === "/finance/invoices" && o?.method === "POST"
    )![1].body;
    expect(body).toMatchObject({ clientId: "c1", amount: 750, status: "draft" });
  });

  it("marks a draft invoice as sent", async () => {
    apiMock.mockImplementation((path: string, options?: { method?: string; body?: unknown }) => {
      if (options?.method === "PATCH" && path.includes("inv")) {
        return Promise.resolve({ ...invoices.items[0], status: "sent" });
      }
      return routeMock(path, options);
    });
    // make inv1 a draft so the Mark sent button shows
    const draftInvoices = {
      items: [{ ...invoices.items[0], status: "draft", storedStatus: "draft" }],
      nextCursor: null
    };
    apiMock.mockImplementation((path: string, options?: { method?: string; body?: unknown }) => {
      if ((options?.method ?? "GET") === "GET" && path.startsWith("/finance/invoices"))
        return Promise.resolve(draftInvoices);
      return routeMock(path, options);
    });
    renderPage();
    await screen.findByTestId("invoices-tab");
    fireEvent.click(screen.getByRole("button", { name: /mark sent/i }));
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/finance/invoices/inv1",
        expect.objectContaining({ method: "PATCH", body: { status: "sent" } })
      )
    );
  });

  it("shows reminder messages with a working copy button", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    renderPage();
    fireEvent.click(await screen.findByRole("tab", { name: /reminders/i }));
    const list = await screen.findByTestId("reminders-list");
    expect(list).toHaveTextContent("Beta LLP");
    expect(list).toHaveTextContent("was due on 2026-11-15");
    fireEvent.click(screen.getByRole("button", { name: /copy message/i }));
    await waitFor(() => expect(writeText).toHaveBeenCalledTimes(1));
    expect(writeText.mock.calls[0][0]).toContain("Beta LLP");
    expect(await screen.findByRole("button", { name: /copied/i })).toBeInTheDocument();
  });

  it("renders profitability totals and per-client rows", async () => {
    renderPage();
    fireEvent.click(await screen.findByRole("tab", { name: /profitability/i }));
    const tab = await screen.findByTestId("profitability-tab");
    expect(tab).toHaveTextContent("$800.00"); // total profit
    expect(tab).toHaveTextContent("80% margin");
    expect(screen.getAllByTestId("profit-row").length).toBeGreaterThan(0);
    expect(screen.getAllByTestId("profit-card").length).toBeGreaterThan(0);
    const monthCall = apiMock.mock.calls.find(([p]) =>
      String(p).startsWith("/finance/profitability")
    );
    expect(monthCall?.[0]).toMatch(/\/finance\/profitability\?month=\d{4}-\d{2}$/);
  });

  it("edits a retainer inline", async () => {
    renderPage();
    fireEvent.click(await screen.findByRole("tab", { name: /retainers/i }));
    const tab = await screen.findByTestId("retainers-tab");
    expect(tab).toHaveTextContent("$1,000.00");
    fireEvent.click(screen.getAllByRole("button", { name: "Edit" })[0]);
    const input = await screen.findByLabelText(/monthly retainer for acme co/i);
    fireEvent.change(input, { target: { value: "1200" } });
    fireEvent.submit(input.closest("form")!);
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/finance/clients/c1/retainer",
        expect.objectContaining({ method: "PATCH", body: { retainerMonthly: 1200 } })
      )
    );
  });

  it("surfaces a friendly error when finance access is denied", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path.startsWith("/clients")) return Promise.resolve(clients);
      return Promise.reject(
        new ApiError("FORBIDDEN", "You do not have access to this resource.", 403)
      );
    });
    renderPage();
    expect(
      await screen.findByText(/couldn't load invoices: you do not have access/i)
    ).toBeInTheDocument();
  });
});
