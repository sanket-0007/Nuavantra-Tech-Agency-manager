import { useEffect, useMemo, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { checkPassword } from "@/lib/password";
import { ROUTES } from "@/lib/routes";
import { AuthShell } from "./AuthShell";
import { PasswordStrength } from "./PasswordStrength";

const schema = z
  .object({
    agencyName: z.string().trim().min(2, "Agency name must be at least 2 characters").max(120),
    displayName: z.string().trim().max(120).optional(),
    email: z.string().trim().email("Enter a valid email address").max(254),
    password: z.string().refine((v) => checkPassword(v).valid, {
      message: "Password does not meet the policy below"
    }),
    confirmPassword: z.string(),
    tosAccepted: z
      .boolean()
      .refine((v) => v === true, { message: "You must accept the Terms and Privacy Policy" })
  })
  .refine((d) => d.password === d.confirmPassword, {
    path: ["confirmPassword"],
    message: "Passwords do not match"
  });

type FormValues = z.infer<typeof schema>;

const PENDING_KEY = "nt-pending-registration";

export function readPendingRegistration(): { agencyName: string; displayName?: string } | null {
  try {
    const raw = sessionStorage.getItem(PENDING_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function friendlyAuthError(code: string | undefined): string {
  switch (code) {
    case "auth/email-already-in-use":
      return "An account with this email already exists. Try logging in instead.";
    case "auth/invalid-email":
      return "Enter a valid email address.";
    case "auth/weak-password":
      return "That password is too weak.";
    case "auth/operation-not-allowed":
      return "Email/password sign-in is not enabled yet. Contact support.";
    case "auth/network-request-failed":
      return "Network error — check your connection and try again.";
    default:
      return "Something went wrong creating your account. Please try again.";
  }
}

export default function SignupPage() {
  const { user, emailVerified, me, meError, signUp, completeRegistration } = useAuth();
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const pending = useMemo(() => readPendingRegistration(), []);
  const needsCompletion = !!user && emailVerified && !me && meError?.code === "NOT_REGISTERED";

  const {
    register,
    handleSubmit,
    setValue,
    watch,
    formState: { errors }
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      agencyName: pending?.agencyName ?? "",
      displayName: pending?.displayName ?? "",
      email: user?.email ?? "",
      password: "",
      confirmPassword: "",
      tosAccepted: false
    }
  });

  useEffect(() => {
    if (user?.email && !watch("email")) setValue("email", user.email);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user]);

  if (user && emailVerified && me) return <Navigate to={ROUTES.admin} replace />;
  if (user && !emailVerified) return <Navigate to={ROUTES.verifyEmail} replace />;

  async function onSignup(values: FormValues) {
    setBusy(true);
    setFormError(null);
    try {
      if (needsCompletion) {
        await completeRegistration({
          agencyName: values.agencyName,
          displayName: values.displayName || undefined
        });
        navigate(ROUTES.admin, { replace: true });
        return;
      }
      await signUp(values.email, values.password, values.displayName || values.email.split("@")[0]);
      sessionStorage.setItem(
        PENDING_KEY,
        JSON.stringify({ agencyName: values.agencyName, displayName: values.displayName })
      );
      navigate(ROUTES.verifyEmail, { replace: true });
    } catch (e) {
      const code =
        e && typeof e === "object" && "code" in e ? (e as { code?: string }).code : undefined;
      setFormError(friendlyAuthError(code));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title={needsCompletion ? "Complete your agency setup" : "Create your agency account"}
      subtitle={
        needsCompletion
          ? "Your email is verified — name your workspace to finish registration."
          : "One workspace for your whole agency. Email verification required."
      }
      footer={
        <p className="text-center text-sm text-slate-500 dark:text-slate-400">
          Already have an account?{" "}
          <Link to={ROUTES.adminLogin} className="font-semibold text-brand-600 hover:underline dark:text-brand-400">
            Admin Login
          </Link>
        </p>
      }
    >
      {formError && (
        <Alert variant="error" className="mb-4">
          {formError}
        </Alert>
      )}
      <form onSubmit={handleSubmit(onSignup)} className="space-y-4" noValidate>
        <div>
          <Label htmlFor="agencyName">Agency name</Label>
          <Input
            id="agencyName"
            autoComplete="organization"
            placeholder="e.g. Bright Growth Agency"
            invalid={!!errors.agencyName}
            {...register("agencyName")}
          />
          {errors.agencyName && (
            <p className="mt-1 text-xs text-red-600">{errors.agencyName.message}</p>
          )}
        </div>

        {!needsCompletion && (
          <>
            <div>
              <Label htmlFor="displayName">Your name</Label>
              <Input
                id="displayName"
                autoComplete="name"
                placeholder="e.g. Priya Sharma"
                invalid={!!errors.displayName}
                {...register("displayName")}
              />
            </div>
            <div>
              <Label htmlFor="email">Work email</Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                placeholder="you@agency.com"
                invalid={!!errors.email}
                {...register("email")}
              />
              {errors.email && <p className="mt-1 text-xs text-red-600">{errors.email.message}</p>}
            </div>
            <div>
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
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
              <Label htmlFor="confirmPassword">Confirm password</Label>
              <Input
                id="confirmPassword"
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

        <div className="flex items-start gap-2.5">
          <input
            id="tosAccepted"
            type="checkbox"
            className="mt-1 h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
            {...register("tosAccepted")}
          />
          <label htmlFor="tosAccepted" className="text-xs leading-relaxed text-slate-600 dark:text-slate-400">
            I agree to the{" "}
            <Link to={ROUTES.terms} className="underline hover:text-brand-600" target="_blank">
              Terms of Service
            </Link>{" "}
            and{" "}
            <Link to={ROUTES.privacy} className="underline hover:text-brand-600" target="_blank">
              Privacy Policy
            </Link>
            .
          </label>
        </div>
        {errors.tosAccepted && (
          <p className="text-xs text-red-600">{errors.tosAccepted.message}</p>
        )}

        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? "Creating account…" : needsCompletion ? "Finish setup" : "Create Agency Account"}
        </Button>
      </form>
    </AuthShell>
  );
}
