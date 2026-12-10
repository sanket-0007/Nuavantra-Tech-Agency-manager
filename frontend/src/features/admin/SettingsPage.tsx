/**
 * Agency settings (§17.4) — profile + logo, custom client statuses,
 * shortcuts to the service catalog / team / task templates, notification
 * preferences and security (session info + 2FA setup). Mobile-friendly:
 * every section is a single-column card with big touch targets.
 */
import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  CalendarClock,
  CheckCircle2,
  Download,
  KeyRound,
  LayoutTemplate,
  Link2,
  Save,
  ShieldCheck,
  Trash2,
  UsersRound,
  Wrench
} from "lucide-react";
import { AdminNav } from "@/components/shell/AdminNav";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import { getFirebaseAuth } from "@/lib/firebase";
import { ROUTES } from "@/lib/routes";
import { EmailAuthProvider, reauthenticateWithCredential } from "firebase/auth";
import { formatDate, formatDateTime } from "@/lib/utils";

interface AgencySettings {
  id: string;
  name: string;
  status: string;
  plan: string;
  website: string | null;
  logoUrl: string | null;
  createdAt: string | null;
  customStatuses: string[];
  deletionRequestedAt: string | null;
}

interface SessionInfo {
  uid: string;
  email: string | null;
  role: string;
  agencyId: string | null;
  permissions: string[];
  mfaEnabled: boolean;
  accountCreatedAt: string | null;
  lastLogoutAt: string | null;
}

interface NotificationPrefs {
  dailyReportReminders: boolean;
  approvalRequests: boolean;
  taskAssignments: boolean;
  overdueAlerts: boolean;
  weeklySummary: boolean;
}

const PREF_LABELS: { key: keyof NotificationPrefs; label: string; hint: string }[] = [
  {
    key: "dailyReportReminders",
    label: "Daily report reminders",
    hint: "Nudge the team when daily write-ups are missing"
  },
  {
    key: "approvalRequests",
    label: "Approval requests",
    hint: "When a client approval is requested or decided"
  },
  {
    key: "taskAssignments",
    label: "Task assignments",
    hint: "When you are assigned to a task"
  },
  { key: "overdueAlerts", label: "Overdue alerts", hint: "When tasks pass their due date" },
  { key: "weeklySummary", label: "Weekly summary", hint: "Monday morning week-in-review" }
];

function SectionHead({
  icon: Icon,
  title,
  description
}: {
  icon: typeof Bell;
  title: string;
  description: string;
}) {
  return (
    <div className="mb-3 flex items-start gap-3">
      <span className="mt-0.5 rounded-lg bg-brand-50 p-2 text-brand-600 dark:bg-brand-950/50 dark:text-brand-300">
        <Icon className="h-4 w-4" aria-hidden />
      </span>
      <div>
        <CardTitle className="text-sm">{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </div>
    </div>
  );
}

function triggerDownload(filename: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function SettingsPage() {
  const qc = useQueryClient();

  const agencyQ = useQuery({
    queryKey: ["agency"],
    queryFn: () => api<AgencySettings>("/agencies/me")
  });
  const sessionQ = useQuery({
    queryKey: ["auth", "session"],
    queryFn: () => api<SessionInfo>("/auth/session")
  });
  const prefsQ = useQuery({
    queryKey: ["auth", "notification-prefs"],
    queryFn: () => api<NotificationPrefs>("/auth/notification-prefs")
  });

  // ---------------------------------------------------------- profile form
  const [profile, setProfile] = useState<{
    name: string;
    website: string;
    logoUrl: string;
    contactEmail: string;
  } | null>(null);
  const [profileSaved, setProfileSaved] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [profileSaving, setProfileSaving] = useState(false);

  const loaded = agencyQ.data;
  const form = profile ??
    (loaded
      ? {
          name: loaded.name,
          website: loaded.website ?? "",
          logoUrl: loaded.logoUrl ?? "",
          contactEmail: ""
        }
      : null);

  const saveProfile = async () => {
    if (!form) return;
    setProfileSaving(true);
    setProfileError(null);
    try {
      await api("/agencies/me", {
        method: "PATCH",
        body: {
          name: form.name,
          website: form.website || null,
          logoUrl: form.logoUrl || null,
          ...(form.contactEmail ? { contactEmail: form.contactEmail } : {})
        }
      });
      setProfileSaved(true);
      setTimeout(() => setProfileSaved(false), 2500);
      await qc.invalidateQueries({ queryKey: ["agency"] });
    } catch (e) {
      setProfileError(e instanceof ApiError ? e.message : "Could not save the profile.");
    } finally {
      setProfileSaving(false);
    }
  };

  // ------------------------------------------------------ custom statuses
  const [statusDraft, setStatusDraft] = useState<string[] | null>(null);
  const [statusInput, setStatusInput] = useState("");
  const [statusSaved, setStatusSaved] = useState(false);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [statusSaving, setStatusSaving] = useState(false);

  const statuses = statusDraft ?? loaded?.customStatuses ?? [];

  const saveStatuses = async () => {
    if (!statuses) return;
    setStatusSaving(true);
    setStatusError(null);
    try {
      await api("/agencies/me", { method: "PATCH", body: { customStatuses: statuses } });
      setStatusSaved(true);
      setStatusInput("");
      setTimeout(() => setStatusSaved(false), 2500);
      await qc.invalidateQueries({ queryKey: ["agency"] });
    } catch (e) {
      setStatusError(e instanceof ApiError ? e.message : "Could not save the statuses.");
    } finally {
      setStatusSaving(false);
    }
  };

  // ---------------------------------------------------- notification prefs
  const [prefsDraft, setPrefsDraft] = useState<NotificationPrefs | null>(null);
  const [prefsSaved, setPrefsSaved] = useState(false);
  const [prefsError, setPrefsError] = useState<string | null>(null);
  const [prefsSaving, setPrefsSaving] = useState(false);

  const prefs = prefsDraft ?? prefsQ.data ?? null;

  const savePrefs = async (next: NotificationPrefs) => {
    setPrefsSaving(true);
    setPrefsError(null);
    try {
      await api("/auth/notification-prefs", { method: "PUT", body: next });
      setPrefsSaved(true);
      setTimeout(() => setPrefsSaved(false), 2500);
      await qc.invalidateQueries({ queryKey: ["auth", "notification-prefs"] });
    } catch (e) {
      setPrefsError(e instanceof ApiError ? e.message : "Could not save preferences.");
    } finally {
      setPrefsSaving(false);
    }
  };

  // ------------------------------------------------------------------ 2FA
  const [mfaStep, setMfaStep] = useState<"idle" | "setup" | "verify">("idle");
  const [mfaSecret, setMfaSecret] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [mfaError, setMfaError] = useState<string | null>(null);
  const [mfaBusy, setMfaBusy] = useState(false);

  const startMfa = async () => {
    setMfaBusy(true);
    setMfaError(null);
    try {
      const res = await api<{ secret: string; otpauthUrl: string }>("/auth/mfa/setup", {
        method: "POST"
      });
      setMfaSecret(res.secret);
      setMfaStep("setup");
    } catch (e) {
      setMfaError(e instanceof ApiError ? e.message : "Could not start 2FA setup.");
    } finally {
      setMfaBusy(false);
    }
  };

  const verifyMfa = async () => {
    setMfaBusy(true);
    setMfaError(null);
    try {
      const res = await api<{ enabled: boolean; recoveryCodes: string[] }>(
        "/auth/mfa/verify",
        { method: "POST", body: { code: mfaCode } }
      );
      setRecoveryCodes(res.recoveryCodes);
      setMfaStep("verify");
      await qc.invalidateQueries({ queryKey: ["auth", "session"] });
    } catch (e) {
      setMfaError(e instanceof ApiError ? e.message : "That code did not work — try again.");
    } finally {
      setMfaBusy(false);
    }
  };

  // ---------------------------------------------------------- data export
  const [exportFormat, setExportFormat] = useState<"json" | "csv" | "self" | null>(null);
  const [exportPassword, setExportPassword] = useState("");
  const [exportError, setExportError] = useState<string | null>(null);
  const [exportBusy, setExportBusy] = useState(false);

  const runExport = async () => {
    if (!exportFormat) return;
    setExportBusy(true);
    setExportError(null);
    try {
      const auth = getFirebaseAuth();
      const user = auth.currentUser;
      if (!user?.email) throw new Error("You are not signed in.");
      // §17.5 re-authentication: prove the password, then force-refresh so
      // the backend sees a fresh auth_time claim.
      await reauthenticateWithCredential(
        user,
        EmailAuthProvider.credential(user.email, exportPassword)
      );
      const path = exportFormat === "self" ? "/export/self" : "/export/agency";
      const res = await api<{
        filename: string;
        data?: Record<string, unknown>;
        files?: { name: string; content: string }[];
      }>(path, {
        method: "POST",
        body: exportFormat === "self" ? {} : { format: exportFormat },
        forceRefresh: true
      });
      if (exportFormat === "csv") {
        for (const file of res.files ?? []) {
          triggerDownload(
            file.name,
            new Blob([file.content], { type: "text/csv;charset=utf-8" })
          );
        }
      } else {
        triggerDownload(
          res.filename,
          new Blob([JSON.stringify(res.data ?? res, null, 2)], {
            type: "application/json"
          })
        );
      }
      setExportFormat(null);
      setExportPassword("");
    } catch (e) {
      const msg =
        e instanceof ApiError
          ? e.message
          : e instanceof Error
            ? e.message
            : "Export failed.";
      setExportError(msg);
    } finally {
      setExportBusy(false);
    }
  };

  // ------------------------------------------------------- deletion request
  const [confirmName, setConfirmName] = useState("");
  const [deletionBusy, setDeletionBusy] = useState(false);
  const [deletionError, setDeletionError] = useState<string | null>(null);

  const requestDeletion = async () => {
    setDeletionBusy(true);
    setDeletionError(null);
    try {
      await api("/agencies/me/deletion-request", {
        method: "POST",
        body: { confirmName }
      });
      setConfirmName("");
      await qc.invalidateQueries({ queryKey: ["agency"] });
    } catch (e) {
      setDeletionError(e instanceof ApiError ? e.message : "Request failed.");
    } finally {
      setDeletionBusy(false);
    }
  };

  const cancelDeletion = async () => {
    setDeletionBusy(true);
    setDeletionError(null);
    try {
      await api("/agencies/me/deletion-request", { method: "DELETE" });
      await qc.invalidateQueries({ queryKey: ["agency"] });
    } catch (e) {
      setDeletionError(e instanceof ApiError ? e.message : "Cancel failed.");
    } finally {
      setDeletionBusy(false);
    }
  };

  if (agencyQ.isLoading) return <LoadingBlock label="Loading settings…" />;
  if (agencyQ.isError) {
    return (
      <DashboardShell workspaceLabel="Settings">
        <AdminNav />
        <div className="mx-auto w-full max-w-3xl px-4 pb-16 sm:px-6">
          <PageError
            message={
              agencyQ.error instanceof ApiError
                ? `Couldn't load settings: ${agencyQ.error.message}`
                : "Couldn't load settings — unknown error."
            }
            onRetry={() => void agencyQ.refetch()}
          />
        </div>
      </DashboardShell>
    );
  }

  return (
    <DashboardShell workspaceLabel="Settings">
      <AdminNav />
      <div className="mx-auto w-full max-w-3xl space-y-5 px-4 pb-16 sm:px-6">
        <div>
          <h1 className="text-xl font-semibold text-slate-800 dark:text-slate-100">Settings</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Agency profile, statuses, preferences and security for Nuavantra Tech.
          </p>
        </div>

        {/* ------------------------------------------------------- profile */}
        <Card data-testid="settings-profile">
          <SectionHead
            icon={Link2}
            title="Agency profile & logo"
            description="Shown on client-facing surfaces and your team's dashboards."
          />
          {form && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3">
                {loaded?.logoUrl ? (
                  <img
                    src={loaded.logoUrl}
                    alt="Agency logo"
                    className="h-12 w-12 rounded-lg border border-slate-200 object-cover dark:border-slate-700"
                    data-testid="logo-preview"
                  />
                ) : (
                  <span
                    className="flex h-12 w-12 items-center justify-center rounded-lg bg-slate-100 text-xs font-bold text-slate-500 dark:bg-slate-800"
                    data-testid="logo-placeholder"
                  >
                    Logo
                  </span>
                )}
                <p className="text-xs text-slate-500">
                  Paste an image URL (https) — it appears in the header and reports.
                </p>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm">
                  <span className="text-slate-600 dark:text-slate-300">Agency name</span>
                  <input
                    data-testid="profile-name"
                    value={form.name}
                    onChange={(e) => setProfile({ ...form, name: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </label>
                <label className="block text-sm">
                  <span className="text-slate-600 dark:text-slate-300">Contact email</span>
                  <input
                    data-testid="profile-email"
                    type="email"
                    value={form.contactEmail}
                    placeholder="hello@agency.com"
                    onChange={(e) => setProfile({ ...form, contactEmail: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </label>
                <label className="block text-sm sm:col-span-2">
                  <span className="text-slate-600 dark:text-slate-300">Website</span>
                  <input
                    data-testid="profile-website"
                    value={form.website}
                    placeholder="https://example.com"
                    onChange={(e) => setProfile({ ...form, website: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </label>
                <label className="block text-sm sm:col-span-2">
                  <span className="text-slate-600 dark:text-slate-300">Logo URL</span>
                  <input
                    data-testid="profile-logo"
                    value={form.logoUrl}
                    placeholder="https://example.com/logo.png"
                    onChange={(e) => setProfile({ ...form, logoUrl: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </label>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <Button onClick={() => void saveProfile()} disabled={profileSaving} data-testid="save-profile">
                  <Save className="h-4 w-4" /> {profileSaving ? "Saving…" : "Save profile"}
                </Button>
                {profileSaved && (
                  <span className="text-xs font-medium text-emerald-600" data-testid="profile-saved">
                    Saved ✓
                  </span>
                )}
                {profileError && <span className="text-xs text-rose-600">{profileError}</span>}
              </div>
            </div>
          )}
        </Card>

        {/* ----------------------------------------------- custom statuses */}
        <Card data-testid="settings-statuses">
          <SectionHead
            icon={CheckCircle2}
            title="Custom client statuses"
            description="Your own pipeline stages, on top of the built-in active/inactive ones."
          />
          <div className="flex flex-wrap gap-2" data-testid="status-chips">
            {statuses.length === 0 && (
              <p className="text-sm text-slate-500">No custom statuses yet.</p>
            )}
            {statuses.map((s) => (
              <Badge key={s} variant="neutral" className="gap-1 pr-1">
                {s}
                <button
                  type="button"
                  aria-label={`Remove ${s}`}
                  onClick={() => setStatusDraft(statuses.filter((x) => x !== s))}
                  className="rounded-full px-1.5 text-slate-400 hover:text-rose-600"
                >
                  ×
                </button>
              </Badge>
            ))}
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <input
              data-testid="status-input"
              value={statusInput}
              maxLength={32}
              placeholder="e.g. Onboarding"
              onChange={(e) => setStatusInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  const v = statusInput.trim();
                  if (v && !statuses.some((x) => x.toLowerCase() === v.toLowerCase())) {
                    setStatusDraft([...statuses, v]);
                    setStatusInput("");
                  }
                }
              }}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
            <Button
              size="sm"
              variant="secondary"
              data-testid="add-status"
              onClick={() => {
                const v = statusInput.trim();
                if (v && !statuses.some((x) => x.toLowerCase() === v.toLowerCase())) {
                  setStatusDraft([...statuses, v]);
                  setStatusInput("");
                }
              }}
            >
              Add
            </Button>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Button
              size="sm"
              onClick={() => void saveStatuses()}
              disabled={statusSaving}
              data-testid="save-statuses"
            >
              {statusSaving ? "Saving…" : "Save statuses"}
            </Button>
            {statusSaved && (
              <span className="text-xs font-medium text-emerald-600" data-testid="statuses-saved">
                Saved ✓
              </span>
            )}
            {statusError && <span className="text-xs text-rose-600">{statusError}</span>}
          </div>
        </Card>

        {/* ------------------------------------------------ workspace links */}
        <Card data-testid="settings-workspace">
          <SectionHead
            icon={Wrench}
            title="Workspace"
            description="Catalogs and team management live on their own pages."
          />
          <div className="grid gap-3 sm:grid-cols-3">
            <Link
              to={ROUTES.adminServices}
              className="rounded-xl border border-slate-200 p-4 hover:border-brand-400 hover:bg-brand-50/40 dark:border-slate-800 dark:hover:border-brand-700"
              data-testid="link-services"
            >
              <LayoutTemplate className="h-5 w-5 text-brand-600" aria-hidden />
              <p className="mt-2 text-sm font-semibold">Service catalog</p>
              <p className="text-xs text-slate-500">Packages, pricing and deliverables</p>
            </Link>
            <Link
              to={ROUTES.adminEmployees}
              className="rounded-xl border border-slate-200 p-4 hover:border-brand-400 hover:bg-brand-50/40 dark:border-slate-800 dark:hover:border-brand-700"
              data-testid="link-team"
            >
              <UsersRound className="h-5 w-5 text-brand-600" aria-hidden />
              <p className="mt-2 text-sm font-semibold">Team & invites</p>
              <p className="text-xs text-slate-500">Members, roles and invitations</p>
            </Link>
            <Link
              to={ROUTES.adminTasks}
              className="rounded-xl border border-slate-200 p-4 hover:border-brand-400 hover:bg-brand-50/40 dark:border-slate-800 dark:hover:border-brand-700"
              data-testid="link-templates"
            >
              <CalendarClock className="h-5 w-5 text-brand-600" aria-hidden />
              <p className="mt-2 text-sm font-semibold">Task templates</p>
              <p className="text-xs text-slate-500">Reusable task blueprints</p>
            </Link>
          </div>
        </Card>

        {/* -------------------------------------------------- notifications */}
        <Card data-testid="settings-notifications">
          <SectionHead
            icon={Bell}
            title="Notification preferences"
            description="Choose what reaches you inside Nuavantra Tech."
          />
          {prefsQ.isLoading || !prefs ? (
            <LoadingBlock label="Loading preferences…" />
          ) : (
            <>
              <ul className="space-y-2">
                {PREF_LABELS.map(({ key, label, hint }) => (
                  <li
                    key={key}
                    className="flex items-center justify-between gap-3 rounded-lg border border-slate-100 p-3 dark:border-slate-800"
                  >
                    <div>
                      <p className="text-sm font-medium text-slate-700 dark:text-slate-300">
                        {label}
                      </p>
                      <p className="text-xs text-slate-500">{hint}</p>
                    </div>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={prefs[key]}
                      aria-label={label}
                      data-testid={`pref-${key}`}
                      onClick={() => {
                        const next = { ...prefs, [key]: !prefs[key] };
                        setPrefsDraft(next);
                        void savePrefs(next);
                      }}
                      className={`relative h-7 w-12 shrink-0 rounded-full transition-colors focus-ring ${
                        prefs[key] ? "bg-brand-600" : "bg-slate-300 dark:bg-slate-600"
                      }`}
                    >
                      <span
                        className={`absolute top-1 h-5 w-5 rounded-full bg-white shadow transition-all ${
                          prefs[key] ? "left-6" : "left-1"
                        }`}
                      />
                    </button>
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex items-center gap-3">
                {prefsSaved && (
                  <span className="text-xs font-medium text-emerald-600" data-testid="prefs-saved">
                    Saved ✓
                  </span>
                )}
                {prefsError && <span className="text-xs text-rose-600">{prefsError}</span>}
                {prefsSaving && <span className="text-xs text-slate-500">Saving…</span>}
              </div>
            </>
          )}
        </Card>

        {/* ------------------------------------------------------- security */}
        <Card data-testid="settings-security">
          <SectionHead
            icon={ShieldCheck}
            title="Security"
            description="Your session and two-factor authentication."
          />
          {sessionQ.isLoading ? (
            <LoadingBlock label="Loading session…" />
          ) : sessionQ.isError ? (
            <PageError
              message={
                sessionQ.error instanceof ApiError
                  ? `Couldn't load the session: ${sessionQ.error.message}`
                  : "Couldn't load the session — unknown error."
              }
              onRetry={() => void sessionQ.refetch()}
            />
          ) : (
            sessionQ.data && (
              <div className="space-y-4">
                <dl className="grid gap-2 text-sm sm:grid-cols-2" data-testid="session-info">
                  <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900/60">
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Signed in as</dt>
                    <dd className="font-medium" data-testid="session-email">
                      {sessionQ.data.email ?? sessionQ.data.uid}
                    </dd>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900/60">
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Role</dt>
                    <dd className="font-medium" data-testid="session-role">
                      {sessionQ.data.role}
                    </dd>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900/60">
                    <dt className="text-xs uppercase tracking-wide text-slate-500">
                      Account created
                    </dt>
                    <dd>
                      {sessionQ.data.accountCreatedAt
                        ? formatDate(sessionQ.data.accountCreatedAt)
                        : "—"}
                    </dd>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900/60">
                    <dt className="text-xs uppercase tracking-wide text-slate-500">
                      Last sign-out
                    </dt>
                    <dd>
                      {sessionQ.data.lastLogoutAt
                        ? formatDateTime(sessionQ.data.lastLogoutAt)
                        : "—"}
                    </dd>
                  </div>
                </dl>

                <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-800">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-semibold" data-testid="mfa-status">
                        Two-factor authentication:{" "}
                        {sessionQ.data.mfaEnabled ? (
                          <span className="text-emerald-600">enabled</span>
                        ) : (
                          <span className="text-amber-600">off</span>
                        )}
                      </p>
                      <p className="text-xs text-slate-500">
                        Protect your owner account with an authenticator app.
                      </p>
                    </div>
                    {!sessionQ.data.mfaEnabled && mfaStep === "idle" && (
                      <Button
                        size="sm"
                        onClick={() => void startMfa()}
                        disabled={mfaBusy}
                        data-testid="mfa-start"
                      >
                        <KeyRound className="h-4 w-4" />{" "}
                        {mfaBusy ? "Preparing…" : "Set up 2FA"}
                      </Button>
                    )}
                  </div>

                  {mfaStep === "setup" && (
                    <div className="mt-3 space-y-2" data-testid="mfa-setup">
                      <p className="text-sm text-slate-600 dark:text-slate-300">
                        Add this secret to your authenticator app, then enter the 6-digit code:
                      </p>
                      <code
                        className="block break-all rounded-lg bg-slate-100 p-2 text-xs dark:bg-slate-900"
                        data-testid="mfa-secret"
                      >
                        {mfaSecret}
                      </code>
                      <div className="flex flex-wrap gap-2">
                        <input
                          data-testid="mfa-code"
                          inputMode="numeric"
                          autoComplete="one-time-code"
                          maxLength={6}
                          placeholder="123456"
                          value={mfaCode}
                          onChange={(e) => setMfaCode(e.target.value.replace(/\D/g, ""))}
                          className="w-36 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                        />
                        <Button
                          size="sm"
                          onClick={() => void verifyMfa()}
                          disabled={mfaBusy || mfaCode.length !== 6}
                          data-testid="mfa-verify"
                        >
                          {mfaBusy ? "Verifying…" : "Verify & enable"}
                        </Button>
                      </div>
                      {mfaError && <p className="text-xs text-rose-600">{mfaError}</p>}
                    </div>
                  )}

                  {mfaStep === "verify" && recoveryCodes && (
                    <div className="mt-3" data-testid="mfa-recovery">
                      <p className="text-sm font-medium text-emerald-600">
                        2FA enabled — store these recovery codes somewhere safe:
                      </p>
                      <ul className="mt-2 grid grid-cols-2 gap-1 font-mono text-xs sm:grid-cols-3">
                        {recoveryCodes.map((c) => (
                          <li key={c} className="rounded bg-slate-100 p-1 dark:bg-slate-900">
                            {c}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>

                <p className="text-xs text-slate-500">
                  Locked out?{" "}
                  <Link
                    to={ROUTES.forgotPassword}
                    className="font-semibold text-brand-600 underline-offset-2 hover:underline"
                  >
                    Reset your password
                  </Link>
                  .
                </p>
              </div>
            )
          )}
        </Card>

        {/* --------------------------------------------------- data export */}
        <Card data-testid="settings-export">
          <SectionHead
            icon={Download}
            title="Data export"
            description="Download everything in this agency (JSON or per-collection CSV). Requires your password."
          />
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              onClick={() => {
                setExportFormat("json");
                setExportError(null);
              }}
              data-testid="export-json"
            >
              <Download className="h-4 w-4" /> Export JSON
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => {
                setExportFormat("csv");
                setExportError(null);
              }}
              data-testid="export-csv"
            >
              <Download className="h-4 w-4" /> Export CSV
            </Button>
            <Button
              size="sm"
              variant="ghost"
              data-testid="export-self"
              onClick={() => {
                setExportFormat("self");
                setExportError(null);
              }}
            >
              Download my data
            </Button>
          </div>

          {exportFormat && (
            <div className="mt-4 rounded-xl border border-slate-200 p-4 dark:border-slate-800" data-testid="export-modal">
              <p className="text-sm font-medium">
                Confirm your password to export{" "}
                {exportFormat === "self" ? "your personal data" : exportFormat.toUpperCase()}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                For your security, exports require re-authentication.
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                <input
                  type="password"
                  autoComplete="current-password"
                  placeholder="Password"
                  value={exportPassword}
                  onChange={(e) => setExportPassword(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void runExport();
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  data-testid="export-password"
                />
                <Button
                  size="sm"
                  onClick={() => void runExport()}
                  disabled={exportBusy || !exportPassword}
                  data-testid="export-confirm"
                >
                  {exportBusy ? "Exporting…" : "Confirm & download"}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    setExportFormat(null);
                    setExportPassword("");
                    setExportError(null);
                  }}
                >
                  Cancel
                </Button>
              </div>
              {exportError && (
                <p className="mt-2 text-xs text-rose-600" data-testid="export-error">
                  {exportError}
                </p>
              )}
            </div>
          )}
          {exportBusy && !exportFormat && (
            <p className="mt-2 text-xs text-slate-500">Working…</p>
          )}
        </Card>

        {/* ---------------------------------------------------- danger zone */}
        <Card data-testid="settings-danger">
          <SectionHead
            icon={Trash2}
            title="Danger zone"
            description="Request agency deletion. Nothing is deleted automatically — the request goes to platform review."
          />
          {loaded?.deletionRequestedAt ? (
            <div className="flex flex-wrap items-center gap-3">
              <Badge variant="danger">Deletion requested</Badge>
              <span className="text-xs text-slate-500">
                Requested {formatDateTime(loaded.deletionRequestedAt)}
              </span>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => void cancelDeletion()}
                disabled={deletionBusy}
                data-testid="cancel-deletion"
              >
                Withdraw request
              </Button>
            </div>
          ) : (
            <div className="space-y-2">
              <label className="block text-sm">
                <span className="text-slate-600 dark:text-slate-300">
                  Type the agency name to confirm
                </span>
                <input
                  value={confirmName}
                  placeholder={loaded?.name ?? "Agency name"}
                  onChange={(e) => setConfirmName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  data-testid="deletion-confirm"
                />
              </label>
              <Button
                size="sm"
                variant="danger"
                onClick={() => void requestDeletion()}
                disabled={deletionBusy || confirmName !== loaded?.name}
                data-testid="request-deletion"
              >
                {deletionBusy ? "Submitting…" : "Request deletion"}
              </Button>
              {deletionError && (
                <p className="text-xs text-rose-600" data-testid="deletion-error">
                  {deletionError}
                </p>
              )}
            </div>
          )}
          {loaded?.deletionRequestedAt && deletionError && (
            <p className="mt-2 text-xs text-rose-600">{deletionError}</p>
          )}
        </Card>
      </div>
    </DashboardShell>
  );
}

export default SettingsPage;
