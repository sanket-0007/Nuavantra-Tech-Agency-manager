import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import SettingsPage from "@/features/admin/SettingsPage";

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

const reauthMock = vi.hoisted(() => vi.fn());

vi.mock("firebase/auth", () => ({
  EmailAuthProvider: { credential: (email: string, password: string) => ({ email, password }) },
  reauthenticateWithCredential: reauthMock
}));

vi.mock("@/lib/firebase", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/firebase")>();
  return {
    ...actual,
    getFirebaseAuth: () => ({ currentUser: { email: "ada@x.com" } })
  };
});

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    me: {
      user: { uid: "admin1", email: "ada@x.com", displayName: "Ada", role: "agencyAdmin" },
      agency: { id: "ag1", name: "Nuavantra Tech", status: "active" }
    },
    signOut: vi.fn(),
    loadMe: vi.fn()
  })
}));

const agency = {
  id: "ag1",
  name: "Nuavantra Tech",
  status: "active",
  plan: "free",
  website: "https://nuavantra.example",
  logoUrl: null,
  createdAt: "2026-01-01T00:00:00Z",
  customStatuses: ["Lead", "Onboarding"],
  deletionRequestedAt: null as string | null,
  limits: { maxEmployees: 5, maxClients: 10 }
};

const session = {
  uid: "admin1",
  email: "ada@x.com",
  role: "agencyAdmin",
  agencyId: "ag1",
  permissions: ["settings:write", "finance:read"],
  mfaEnabled: false,
  accountCreatedAt: "2026-01-01T00:00:00Z",
  lastLogoutAt: "2026-12-07T18:00:00Z"
};

const prefs = {
  dailyReportReminders: true,
  approvalRequests: true,
  taskAssignments: true,
  overdueAlerts: true,
  weeklySummary: true
};

let agencyState = { ...agency };

function routeMock(path: string, opts?: { method?: string; body?: unknown }) {
  if (path.startsWith("/agencies/me/deletion-request")) {
    if (opts?.method === "DELETE") {
      agencyState = { ...agencyState, deletionRequestedAt: null };
      return Promise.resolve({ status: "cancelled" });
    }
    agencyState = { ...agencyState, deletionRequestedAt: "2026-12-09T07:00:00Z" };
    return Promise.resolve({ status: "pending", requestedAt: "2026-12-09T07:00:00Z" });
  }
  if (path.startsWith("/agencies/me")) return Promise.resolve(agencyState);
  if (path.startsWith("/export/agency")) {
    return Promise.resolve({
      filename: "nuavantra-export-ag1.json",
      data: { agency: { id: "ag1" } }
    });
  }
  if (path.startsWith("/export/self")) {
    return Promise.resolve({
      filename: "nuavantra-my-data-admin1.json",
      data: { profile: { uid: "admin1" } }
    });
  }
  if (path.startsWith("/auth/session")) return Promise.resolve(session);
  if (path.startsWith("/auth/notification-prefs")) return Promise.resolve(prefs);
  if (path.startsWith("/auth/mfa/setup")) {
    return Promise.resolve({ secret: "JBSWY3DPEHPK3PXP", otpauthUrl: "otpauth://totp/x" });
  }
  if (path.startsWith("/auth/mfa/verify")) {
    return Promise.resolve({ enabled: true, recoveryCodes: ["abcd-1234", "efgh-5678"] });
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
        <SettingsPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  apiMock.mockReset();
  reauthMock.mockReset();
  reauthMock.mockResolvedValue(undefined);
  agencyState = { ...agency };
  apiMock.mockImplementation(
    (path: string, opts?: { method?: string }) => routeMock(path, opts)
  );
});

describe("SettingsPage", () => {
  it("loads profile, statuses, session and preferences", async () => {
    renderPage();
    expect(await screen.findByTestId("settings-profile")).toBeInTheDocument();
    expect(screen.getByTestId("profile-name")).toHaveValue("Nuavantra Tech");
    expect(screen.getByTestId("profile-website")).toHaveValue("https://nuavantra.example");
    expect(screen.getByTestId("logo-placeholder")).toBeInTheDocument();

    expect(screen.getByTestId("status-chips")).toHaveTextContent("Lead");
    expect(screen.getByTestId("status-chips")).toHaveTextContent("Onboarding");

    expect(await screen.findByTestId("session-info")).toBeInTheDocument();
    expect(screen.getByTestId("session-email")).toHaveTextContent("ada@x.com");
    expect(screen.getByTestId("session-role")).toHaveTextContent("agencyAdmin");
    expect(screen.getByTestId("mfa-status")).toHaveTextContent("off");

    expect(await screen.findByTestId("settings-notifications")).toBeInTheDocument();
    expect(screen.getByTestId("pref-weeklySummary")).toHaveAttribute("aria-checked", "true");

    // workspace shortcuts point at the existing pages
    expect(screen.getByTestId("link-services")).toHaveAttribute("href", "/admin/services");
    expect(screen.getByTestId("link-team")).toHaveAttribute("href", "/admin/employees");
    expect(screen.getByTestId("link-templates")).toHaveAttribute("href", "/admin/tasks");
  });

  it("saves profile edits through PATCH /agencies/me", async () => {
    renderPage();
    const name = await screen.findByTestId("profile-name");
    fireEvent.change(name, { target: { value: "Nuavantra Tech Pvt Ltd" } });
    const logo = screen.getByTestId("profile-logo");
    fireEvent.change(logo, { target: { value: "https://x.example/logo.png" } });
    fireEvent.click(screen.getByTestId("save-profile"));

    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/agencies/me",
        expect.objectContaining({
          method: "PATCH",
          body: expect.objectContaining({
            name: "Nuavantra Tech Pvt Ltd",
            logoUrl: "https://x.example/logo.png"
          })
        })
      )
    );
    expect(await screen.findByTestId("profile-saved")).toBeInTheDocument();
  });

  it("adds and removes custom statuses then saves them", async () => {
    renderPage();
    const input = await screen.findByTestId("status-input");
    fireEvent.change(input, { target: { value: "Retainer" } });
    fireEvent.click(screen.getByTestId("add-status"));
    expect(screen.getByTestId("status-chips")).toHaveTextContent("Retainer");

    // remove the built-in chip 'Lead'
    fireEvent.click(screen.getByRole("button", { name: "Remove Lead" }));
    expect(screen.getByTestId("status-chips")).not.toHaveTextContent("Lead");

    fireEvent.click(screen.getByTestId("save-statuses"));
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/agencies/me",
        expect.objectContaining({
          method: "PATCH",
          body: { customStatuses: ["Onboarding", "Retainer"] }
        })
      )
    );
    expect(await screen.findByTestId("statuses-saved")).toBeInTheDocument();
  });

  it("toggles a notification preference and PUTs the full set", async () => {
    renderPage();
    const toggle = await screen.findByTestId("pref-overdueAlerts");
    expect(toggle).toHaveAttribute("aria-checked", "true");
    fireEvent.click(toggle);

    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/auth/notification-prefs",
        expect.objectContaining({
          method: "PUT",
          body: expect.objectContaining({ overdueAlerts: false, weeklySummary: true })
        })
      )
    );
    expect(await screen.findByTestId("prefs-saved")).toBeInTheDocument();
    expect(toggle).toHaveAttribute("aria-checked", "false");
  });

  it("runs the 2FA setup → verify flow and shows recovery codes", async () => {
    renderPage();
    fireEvent.click(await screen.findByTestId("mfa-start"));

    const secret = await screen.findByTestId("mfa-secret");
    expect(secret).toHaveTextContent("JBSWY3DPEHPK3PXP");
    expect(apiMock).toHaveBeenCalledWith("/auth/mfa/setup", expect.objectContaining({ method: "POST" }));

    fireEvent.change(screen.getByTestId("mfa-code"), { target: { value: "123456" } });
    fireEvent.click(screen.getByTestId("mfa-verify"));

    const codes = await screen.findByTestId("mfa-recovery");
    expect(codes).toHaveTextContent("abcd-1234");
    expect(codes).toHaveTextContent("efgh-5678");
    expect(apiMock).toHaveBeenCalledWith(
      "/auth/mfa/verify",
      expect.objectContaining({ method: "POST", body: { code: "123456" } })
    );
  });

  it("exports JSON after password re-authentication", async () => {
    const createObjectURL = vi.fn(() => "blob:x");
    const revokeObjectURL = vi.fn();
    vi.stubGlobal("URL", { ...URL, createObjectURL, revokeObjectURL });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    renderPage();
    fireEvent.click(await screen.findByTestId("export-json"));
    const modal = await screen.findByTestId("export-modal");
    expect(modal).toHaveTextContent("JSON");

    fireEvent.change(screen.getByTestId("export-password"), {
      target: { value: "hunter22" }
    });
    fireEvent.click(screen.getByTestId("export-confirm"));

    await waitFor(() =>
      expect(reauthMock).toHaveBeenCalledWith(
        expect.objectContaining({ email: "ada@x.com" }),
        expect.objectContaining({ email: "ada@x.com", password: "hunter22" })
      )
    );
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/export/agency",
        expect.objectContaining({
          method: "POST",
          body: { format: "json" },
          forceRefresh: true
        })
      )
    );
    await waitFor(() => expect(createObjectURL).toHaveBeenCalledTimes(1));
    expect(click).toHaveBeenCalled();
    // modal closed after success
    expect(screen.queryByTestId("export-modal")).not.toBeInTheDocument();

    click.mockRestore();
    vi.unstubAllGlobals();
  });

  it("blocks the export when re-authentication fails", async () => {
    reauthMock.mockRejectedValue(new Error("Incorrect password"));
    renderPage();
    fireEvent.click(await screen.findByTestId("export-csv"));
    fireEvent.change(await screen.findByTestId("export-password"), {
      target: { value: "wrong" }
    });
    fireEvent.click(screen.getByTestId("export-confirm"));

    const err = await screen.findByTestId("export-error");
    expect(err).toHaveTextContent("Incorrect password");
    // the export endpoint was never reached
    expect(apiMock).not.toHaveBeenCalledWith("/export/agency", expect.anything());
  });

  it("downloads personal data through the self export", async () => {
    const createObjectURL = vi.fn(() => "blob:x");
    vi.stubGlobal("URL", { ...URL, createObjectURL, revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    renderPage();
    fireEvent.click(await screen.findByTestId("export-self"));
    fireEvent.change(await screen.findByTestId("export-password"), {
      target: { value: "hunter22" }
    });
    fireEvent.click(screen.getByTestId("export-confirm"));

    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/export/self",
        expect.objectContaining({ method: "POST", forceRefresh: true })
      )
    );
    await waitFor(() => expect(createObjectURL).toHaveBeenCalledTimes(1));

    click.mockRestore();
    vi.unstubAllGlobals();
  });

  it("requests deletion with typed confirmation and can withdraw it", async () => {
    renderPage();
    const confirm = await screen.findByTestId("deletion-confirm");
    const requestBtn = screen.getByTestId("request-deletion") as HTMLButtonElement;

    // disabled until the exact agency name is typed
    expect(requestBtn).toBeDisabled();
    fireEvent.change(confirm, { target: { value: "Nuavantra" } });
    expect(requestBtn).toBeDisabled();
    fireEvent.change(confirm, { target: { value: "Nuavantra Tech" } });
    expect(requestBtn).toBeEnabled();

    fireEvent.click(requestBtn);
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/agencies/me/deletion-request",
        expect.objectContaining({
          method: "POST",
          body: { confirmName: "Nuavantra Tech" }
        })
      )
    );

    // after refetch the pending request is shown with a withdraw action
    expect(await screen.findByTestId("cancel-deletion")).toBeInTheDocument();
    expect(screen.getByText("Deletion requested")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("cancel-deletion"));
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/agencies/me/deletion-request",
        expect.objectContaining({ method: "DELETE" })
      )
    );
    await waitFor(() =>
      expect(screen.queryByText("Deletion requested")).not.toBeInTheDocument()
    );
  });

  it("shows a retryable error when settings fail to load", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path.startsWith("/agencies/me")) return Promise.reject(new Error("boom"));
      return routeMock(path);
    });
    renderPage();
    expect(await screen.findByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});
