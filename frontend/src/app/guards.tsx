import { Navigate, useLocation } from "react-router-dom";
import { useState, type ReactNode } from "react";
import { LogOut, ShieldCheck } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { homeForRole, loginPageForRole, ROUTES } from "@/lib/routes";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { Logo } from "@/components/brand/Logo";
import type { Role } from "@/lib/types";

export function FullScreenLoader({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-3" role="status">
      <Spinner className="h-8 w-8" />
      <p className="text-sm text-slate-500 dark:text-slate-400">{label}</p>
    </div>
  );
}

function MfaGate({ onSuccess }: { onSuccess: () => void }) {
  const { challengeMfa, signOut } = useAuth();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await challengeMfa(code.trim());
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That code is not correct.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center px-4">
      <div className="card w-full max-w-md p-6 sm:p-8">
        <Logo className="mb-6 justify-center" />
        <div className="mb-2 flex items-center justify-center gap-2 text-brand-600 dark:text-brand-400">
          <ShieldCheck className="h-5 w-5" />
          <h1 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
            Two-factor authentication
          </h1>
        </div>
        <p className="mb-5 text-center text-sm text-slate-500 dark:text-slate-400">
          Enter the 6-digit code from your authenticator app (or a recovery code).
        </p>
        {error && (
          <Alert variant="error" className="mb-4">
            {error}
          </Alert>
        )}
        <form onSubmit={submit} className="space-y-4">
          <div>
            <Label htmlFor="mfa-code">Authentication code</Label>
            <Input
              id="mfa-code"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              inputMode="text"
              autoComplete="one-time-code"
              placeholder="123456"
              required
              className="mt-1 text-center text-lg tracking-[0.4em]"
            />
          </div>
          <Button type="submit" disabled={busy || code.trim().length < 6} className="w-full">
            {busy ? "Verifying…" : "Verify"}
          </Button>
        </form>
        <button
          onClick={() => void signOut()}
          className="mt-4 flex w-full items-center justify-center gap-1.5 text-sm text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
        >
          <LogOut className="h-4 w-4" /> Sign out
        </button>
      </div>
    </div>
  );
}

function WorkspaceBlocked({ code }: { code: string }) {
  const { signOut } = useAuth();
  const isPending = code === "AGENCY_PENDING";
  return (
    <div className="flex min-h-screen flex-col items-center justify-center px-4">
      <div className="card w-full max-w-md p-8 text-center">
        <Logo className="mb-5 justify-center" />
        <h1 className="mb-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
          {isPending ? "Your agency is awaiting approval" : "This workspace is paused"}
        </h1>
        <p className="mb-6 text-sm text-slate-500 dark:text-slate-400">
          {isPending
            ? "A Nuavantra Tech operator must approve your agency before the workspace opens. You will get access as soon as it's approved."
            : "This workspace has been suspended by Nuavantra Tech. Contact support if you think this is a mistake."}
        </p>
        <Button variant="secondary" onClick={() => void signOut()}>
          Sign out
        </Button>
      </div>
    </div>
  );
}

/** Route guard: authentication → email verification → registration → role → MFA → status. */
export function RequireRole({ role, children }: { role: Role; children: ReactNode }) {
  const { initializing, user, claims, me, meError, loadMe } = useAuth();
  const location = useLocation();

  if (initializing) return <FullScreenLoader />;
  if (!user) {
    return <Navigate to={loginPageForRole(role)} state={{ from: location.pathname }} replace />;
  }
  if (!user.emailVerified) return <Navigate to={ROUTES.verifyEmail} replace />;
  if (meError?.code === "NOT_REGISTERED") return <Navigate to={ROUTES.signup} replace />;

  const statusCodes = ["AGENCY_PENDING", "AGENCY_SUSPENDED", "ACCOUNT_DISABLED", "ACCOUNT_NOT_FOUND"];
  if (meError && statusCodes.includes(meError.code)) {
    return <WorkspaceBlocked code={meError.code} />;
  }

  if (claims.role && claims.role !== role) {
    return <Navigate to={homeForRole(claims.role)} replace />;
  }

  // superAdmin must complete TOTP before any platform surface renders
  if (role === "superAdmin" && me?.mfaRequired) {
    return <MfaGate onSuccess={() => void loadMe({ forceRefresh: true })} />;
  }

  if (!me && !meError) return <FullScreenLoader label="Loading your workspace…" />;
  if (meError && !statusCodes.includes(meError.code) && meError.code !== "NOT_REGISTERED") {
    return (
      <div className="flex min-h-screen items-center justify-center px-4">
        <Alert variant="error" className="max-w-md">
          {meError.message}{" "}
          <button className="underline" onClick={() => void loadMe()}>
            Retry
          </button>
        </Alert>
      </div>
    );
  }

  return <>{children}</>;
}
