import { useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { LogOut, Moon, Sun, Bell, UserRound } from "lucide-react";
import { Logo } from "@/components/brand/Logo";
import { Badge } from "@/components/ui/badge";
import { useAuth } from "@/hooks/useAuth";
import { useTheme } from "@/hooks/useTheme";
import { useIdleLogout } from "@/hooks/useIdleLogout";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { ROUTES } from "@/lib/routes";

export function DashboardShell({
  children,
  workspaceLabel
}: {
  children: ReactNode;
  workspaceLabel?: string;
}) {
  const { me, signOut } = useAuth();
  const { theme, toggle } = useTheme();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const { warning } = useIdleLogout(async () => {
    await signOut();
    navigate(ROUTES.landing, { replace: true });
  });

  const initials = (me?.user.displayName || me?.user.email || "?")
    .split(/[\s@.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950">
      {warning && (
        <div className="sticky top-0 z-50 bg-amber-500 px-4 py-2 text-center text-sm font-semibold text-amber-950">
          You'll be signed out for security in under a minute due to inactivity — move any key to stay.
        </div>
      )}
      <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/90 backdrop-blur dark:border-slate-800 dark:bg-slate-900/90">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4">
          <div className="flex items-center gap-3">
            <Logo compact />
            <span className="hidden text-sm font-semibold text-slate-700 sm:block dark:text-slate-200">
              {workspaceLabel || "Dashboard"}
            </span>
            {me?.agency && (
              <Badge variant={me.agency.status === "active" ? "success" : "warning"}>
                {me.agency.status}
              </Badge>
            )}
          </div>
          <div className="flex items-center gap-1.5">
            <button
              aria-label="Notifications (coming soon)"
              disabled
              className="rounded-lg p-2.5 text-slate-400 opacity-60"
              title="Notifications arrive in a later phase"
            >
              <Bell className="h-5 w-5" />
            </button>
            <button
              onClick={toggle}
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              className="rounded-lg p-2.5 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
            >
              {theme === "dark" ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
            </button>
            <div className="relative">
              <button
                onClick={() => setMenuOpen((v) => !v)}
                aria-expanded={menuOpen}
                aria-label="Account menu"
                className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-600 text-xs font-bold text-white focus-ring"
              >
                {initials || <UserRound className="h-4 w-4" />}
              </button>
              {menuOpen && (
                <div
                  className="absolute right-0 mt-2 w-64 rounded-xl border border-slate-200 bg-white p-4 shadow-lg dark:border-slate-700 dark:bg-slate-900"
                  role="menu"
                >
                  <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
                    {me?.user.displayName || me?.user.email}
                  </p>
                  <p className="mt-0.5 truncate text-xs text-slate-500">{me?.user.email}</p>
                  <p className="mt-2 text-xs text-slate-500">
                    Role: <span className="font-medium text-slate-700 dark:text-slate-300">{me?.user.role}</span>
                    {me?.user.jobTitle ? ` · ${me.user.jobTitle}` : ""}
                  </p>
                  <hr className="my-3 border-slate-100 dark:border-slate-800" />
                  <button
                    onClick={async () => {
                      await signOut();
                      navigate(ROUTES.landing, { replace: true });
                    }}
                    className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-sm text-red-600 hover:bg-red-50 dark:hover:bg-red-950/50"
                    role="menuitem"
                  >
                    <LogOut className="h-4 w-4" /> Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6 sm:py-8">{children}</main>
      <footer className="mx-auto max-w-6xl px-4 pb-8 text-center text-xs text-slate-400">
        Nuavantra Tech · Phase 1 workspace
      </footer>
    </div>
  );
}

export function ComingSoonCard({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="card flex h-full flex-col items-center justify-center p-6 text-center">
      <Badge variant="neutral" className="mb-3">
        Coming soon
      </Badge>
      <h3 className="font-semibold text-slate-800 dark:text-slate-200">{title}</h3>
      <p className="mt-1.5 max-w-xs text-sm text-slate-500 dark:text-slate-400">{detail}</p>
    </div>
  );
}

export function PageError({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <Alert variant="error" className="mb-6">
      {message}{" "}
      {onRetry && (
        <button onClick={onRetry} className="font-semibold underline">
          Retry
        </button>
      )}
    </Alert>
  );
}

export function LoadingBlock({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-3 py-16 text-sm text-slate-500" role="status">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
      {label}
    </div>
  );
}

export { Button };
