import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { useAuth } from "@/hooks/useAuth";
import { checkPassword } from "@/lib/password";
import { ROUTES } from "@/lib/routes";
import { AuthShell } from "./AuthShell";
import { PasswordStrength } from "./PasswordStrength";

const INVITE_KEY = "nt-pending-invite";
const NAME_KEY = "nt-pending-name";

const schema = z
  .object({
    displayName: z.string().trim().max(120).optional(),
    email: z.string().trim().email("Enter a valid email address").max(254),
    password: z.string().refine((v) => checkPassword(v).valid, {
      message: "Password does not meet the policy below"
    }),
    confirmPassword: z.string()
  })
  .refine((d) => d.password === d.confirmPassword, {
    path: ["confirmPassword"],
    message: "Passwords do not match"
  });

type FormValues = z.infer<typeof schema>;

function friendlyError(code: string | undefined, fallback: string): string {
  switch (code) {
    case "auth/email-already-in-use":
      return "An account with this email already exists — sign in below to continue.";
    case "auth/invalid-email":
      return "Enter a valid email address.";
    case "auth/too-many-requests":
      return "Too many attempts. Please wait a moment and try again.";
    case "auth/network-request-failed":
      return "Network error — check your connection and try again.";
    default:
      return fallback;
  }
}

export default function JoinPage() {
  const { token = "" } = useParams();
  const { user, emailVerified, me, signIn, signUp, acceptInvite } = useAuth();
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState<"create" | "signin">("create");

  useEffect(() => {
    if (token) sessionStorage.setItem(INVITE_KEY, token);
  }, [token]);

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors }
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { displayName: "", email: "", password: "", confirmPassword: "" }
  });

  // Already signed in, verified, and provisioned → join immediately.
  if (user && emailVerified && user.emailVerified && me?.user) {
    return <Navigate to={ROUTES.employee} replace />;
  }

  async function acceptNow() {
    setBusy(true);
    setFormError(null);
    try {
      const typedName = sessionStorage.getItem(NAME_KEY) || "";
      await acceptInvite(token, typedName);
      sessionStorage.removeItem(INVITE_KEY);
      sessionStorage.removeItem(NAME_KEY);
      navigate(ROUTES.employee, { replace: true });
    } catch (e) {
      const code =
        e && typeof e === "object" && "code" in e ? (e as { code?: string }).code : undefined;
      setFormError(
        friendlyError(
          code,
          e instanceof Error ? e.message : "Could not join the workspace. Check the link and try again."
        )
      );
    } finally {
      setBusy(false);
    }
  }

  async function onSubmit(values: FormValues) {
    setBusy(true);
    setFormError(null);
    try {
      if (values.displayName) sessionStorage.setItem(NAME_KEY, values.displayName);
      let current = user;
      if (!current) {
        try {
          current = await signUp(values.email, values.password, values.displayName || "");
        } catch (e) {
          const code =
            e && typeof e === "object" && "code" in e ? (e as { code?: string }).code : undefined;
          if (code === "auth/email-already-in-use") {
            // Account exists — sign in and continue the same flow.
            await signIn(values.email, values.password);
            setMode("signin");
            setFormError("This email already has an account — we signed you in. Continue below.");
            return;
          }
          throw e;
        }
      }
      if (current && !current.emailVerified) {
        navigate(ROUTES.verifyEmail, { replace: true });
        return;
      }
      await acceptNow();
    } catch (e) {
      const code =
        e && typeof e === "object" && "code" in e ? (e as { code?: string }).code : undefined;
      setFormError(friendlyError(code, "Could not create your account. Please try again."));
    } finally {
      setBusy(false);
    }
  }

  if (!token) {
    return (
      <AuthShell title="Invalid invite link" subtitle="This join link is incomplete.">
        <Link to={ROUTES.landing}>
          <Button className="w-full">Go to homepage</Button>
        </Link>
      </AuthShell>
    );
  }

  // Signed in but email not verified → wait state
  if (user && !emailVerified) {
    return (
      <AuthShell
        title="Verify your email first"
        subtitle={`We sent a verification link to ${user.email}. Click it, then come back to join your team.`}
      >
        <Link to={ROUTES.verifyEmail}>
          <Button className="w-full">Go to verification page</Button>
        </Link>
      </AuthShell>
    );
  }

  // Signed in, verified, but profile not provisioned yet (or already an employee elsewhere)
  if (user && emailVerified) {
    return (
      <AuthShell
        title="Join your workspace"
        subtitle="Confirm to accept the invitation and open your employee dashboard."
      >
        {formError && (
          <Alert variant="error" className="mb-4">
            {formError}
          </Alert>
        )}
        <Button className="w-full" onClick={() => void acceptNow()} disabled={busy}>
          {busy ? "Joining…" : "Accept invite & join"}
        </Button>
        <p className="mt-3 text-center text-xs text-slate-500">
          Signed in as {user.email}. To use a different account, sign out from the login page first.
        </p>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="Join your team on Nuavantra Tech"
      subtitle="You were invited to a workspace. Create your account to accept."
      footer={
        <p className="text-center text-sm text-slate-500 dark:text-slate-400">
          Already a member?{" "}
          <button
            onClick={() => setMode(mode === "create" ? "signin" : "create")}
            className="font-semibold text-brand-600 hover:underline dark:text-brand-400"
            type="button"
          >
            {mode === "create" ? "Sign in instead" : "Create account instead"}
          </button>
        </p>
      }
    >
      {formError && (
        <Alert variant="error" className="mb-4">
          {formError}
        </Alert>
      )}
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        {mode === "create" && (
          <div>
            <Label htmlFor="join-name">Your name</Label>
            <Input
              id="join-name"
              autoComplete="name"
              placeholder="e.g. Rahul Verma"
              invalid={!!errors.displayName}
              {...register("displayName")}
            />
          </div>
        )}
        <div>
          <Label htmlFor="join-email">Email</Label>
          <Input
            id="join-email"
            type="email"
            autoComplete="email"
            placeholder="you@agency.com"
            invalid={!!errors.email}
            {...register("email")}
          />
          {errors.email && <p className="mt-1 text-xs text-red-600">{errors.email.message}</p>}
        </div>
        {mode === "create" && (
          <>
            <div>
              <Label htmlFor="join-password">Password</Label>
              <Input
                id="join-password"
                type="password"
                autoComplete="new-password"
                invalid={!!errors.password}
                {...register("password")}
              />
              <PasswordStrength password={watch("password") || ""} />
              {errors.password && (
                <p className="mt-1 text-xs text-red-600">{errors.password.message}</p>
              )}
            </div>
            <div>
              <Label htmlFor="join-confirm">Confirm password</Label>
              <Input
                id="join-confirm"
                type="password"
                autoComplete="new-password"
                invalid={!!errors.confirmPassword}
                {...register("confirmPassword")}
              />
              {errors.confirmPassword && (
                <p className="mt-1 text-xs text-red-600">{errors.confirmPassword.message}</p>
              )}
            </div>
          </>
        )}
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? (
            <span className="flex items-center gap-2">
              <Spinner className="h-4 w-4 text-white" /> Working…
            </span>
          ) : mode === "create" ? (
            "Create account & join"
          ) : (
            "Sign in & join"
          )}
        </Button>
      </form>
    </AuthShell>
  );
}
