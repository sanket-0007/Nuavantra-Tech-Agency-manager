import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { MailCheck } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";
import { ROUTES, homeForRole } from "@/lib/routes";
import { AuthShell } from "./AuthShell";
import { readPendingRegistration } from "./SignupPage";

export default function VerifyEmailPage() {
  const { user, claims, reloadUser, resendVerification, completeRegistration, loadMe } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [resent, setResent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Auto-check once when the tab regains focus (user clicked the email link).
  useEffect(() => {
    const onFocus = async () => {
      const u = await reloadUser();
      if (u?.emailVerified) await finish();
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function finish() {
    setBusy(true);
    setError(null);
    try {
      if (claims.role) {
        await loadMe({ forceRefresh: true });
        navigate(homeForRole(claims.role), { replace: true });
        return;
      }
      const pending = readPendingRegistration();
      if (pending) {
        await completeRegistration(pending);
        navigate(ROUTES.admin, { replace: true });
        return;
      }
      // No pending context — let signup/join page take over (invite flow resumes there).
      navigate(ROUTES.signup, { replace: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not finish setup. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    setBusy(true);
    setError(null);
    try {
      await resendVerification();
      setResent(true);
    } catch {
      setError("Could not send the email. Try again in a minute.");
    } finally {
      setBusy(false);
    }
  }

  if (!user) {
    return (
      <AuthShell title="Verify your email" subtitle="Sign in first to resend or complete verification.">
        <Link to={ROUTES.adminLogin}>
          <Button className="w-full">Go to login</Button>
        </Link>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="Check your inbox"
      subtitle={`We sent a verification link to ${user.email}. Click it, then come back here.`}
      footer={
        <p className="text-center text-sm text-slate-500 dark:text-slate-400">
          Wrong address?{" "}
          <Link to={ROUTES.landing} className="font-semibold text-brand-600 hover:underline">
            Start over
          </Link>
        </p>
      }
    >
      <div className="mb-5 flex justify-center">
        <span className="rounded-full bg-brand-50 p-4 text-brand-600 dark:bg-brand-950 dark:text-brand-400">
          <MailCheck className="h-8 w-8" aria-hidden />
        </span>
      </div>
      {error && (
        <Alert variant="error" className="mb-4">
          {error}
        </Alert>
      )}
      {resent && (
        <Alert variant="success" className="mb-4">
          Verification email sent — check your inbox (and spam folder).
        </Alert>
      )}
      <div className="space-y-3">
        <Button className="w-full" onClick={() => void finish()} disabled={busy}>
          {busy ? "Checking…" : "I've verified — continue"}
        </Button>
        <Button variant="secondary" className="w-full" onClick={() => void resend()} disabled={busy}>
          Resend verification email
        </Button>
      </div>
      <p className="mt-4 text-center text-xs text-slate-500 dark:text-slate-400">
        The page also checks automatically when you come back from your inbox.
      </p>
    </AuthShell>
  );
}
