import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { ROUTES, homeForRole, loginPageForRole } from "@/lib/routes";
import type { Role } from "@/lib/types";
import { AuthShell } from "./AuthShell";

function friendlySignInError(code: string | undefined): string {
  // Generic messages — never reveal whether an account exists (no enumeration).
  switch (code) {
    case "auth/invalid-credential":
    case "auth/wrong-password":
    case "auth/user-not-found":
      return "Incorrect email or password.";
    case "auth/too-many-requests":
      return "Too many attempts. Please wait a moment and try again.";
    case "auth/user-disabled":
      return "This account has been disabled. Contact support.";
    case "auth/invalid-email":
      return "Enter a valid email address.";
    case "auth/network-request-failed":
      return "Network error — check your connection and try again.";
    default:
      return "Sign-in failed. Please try again.";
  }
}

export function LoginForm({
  role,
  title,
  subtitle
}: {
  role: Role;
  title: string;
  subtitle: string;
}) {
  const { user, emailVerified, claims, signIn } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user && emailVerified) {
    if (claims.role === null) return <Navigate to={ROUTES.signup} replace />;
    if (claims.role !== role) {
      // Signed in, but through the wrong door — send them to their own dashboard.
      return <Navigate to={homeForRole(claims.role)} replace />;
    }
    return <Navigate to={homeForRole(claims.role)} replace />;
  }
  if (user && !emailVerified) return <Navigate to={ROUTES.verifyEmail} replace />;

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const signedIn = await signIn(email.trim(), password);
      await signedIn.getIdTokenResult(true);
      // state updates via onIdTokenChanged; navigation handled above on re-render
      if (!signedIn.emailVerified) {
        navigate(ROUTES.verifyEmail, { replace: true });
      }
    } catch (err) {
      const code =
        err && typeof err === "object" && "code" in err ? (err as { code?: string }).code : undefined;
      setError(friendlySignInError(code));
    } finally {
      setBusy(false);
    }
  }

  const otherRole: Role = role === "employee" ? "agencyAdmin" : "employee";
  const otherLabel = role === "employee" ? "Admin Login" : "Employee Login";

  return (
    <AuthShell
      title={title}
      subtitle={subtitle}
      footer={
        <div className="space-y-2 text-center text-sm text-slate-500 dark:text-slate-400">
          <p>
            Looking for the{" "}
            <Link
              to={loginPageForRole(otherRole)}
              className="font-semibold text-brand-600 hover:underline dark:text-brand-400"
            >
              {otherLabel}
            </Link>
            ?
          </p>
          <Link to={ROUTES.forgotPassword} className="block hover:text-brand-600">
            Forgot password?
          </Link>
        </div>
      }
    >
      {error && (
        <Alert variant="error" className="mb-4">
          {error}
        </Alert>
      )}
      {notice && (
        <Alert variant="info" className="mb-4">
          {notice}
        </Alert>
      )}
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <div>
          <Label htmlFor={`${role}-email`}>Email</Label>
          <Input
            id={`${role}-email`}
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@agency.com"
            required
          />
        </div>
        <div>
          <Label htmlFor={`${role}-password`}>Password</Label>
          <Input
            id={`${role}-password`}
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••••"
            required
          />
        </div>
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </Button>
      </form>
    </AuthShell>
  );
}
