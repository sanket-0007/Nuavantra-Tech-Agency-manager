import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Logo } from "@/components/brand/Logo";
import { ROUTES } from "@/lib/routes";

export function AuthShell({
  title,
  subtitle,
  children,
  footer
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50 dark:bg-slate-950">
      <header className="flex h-16 items-center justify-between px-4 sm:px-6">
        <Link to={ROUTES.landing} aria-label="Nuavantra Tech home">
          <Logo />
        </Link>
        <Link
          to={ROUTES.landing}
          className="text-sm font-medium text-slate-500 hover:text-brand-600 dark:text-slate-400"
        >
          ← Back to site
        </Link>
      </header>
      <main className="flex flex-1 items-center justify-center px-4 py-8">
        <div className="card w-full max-w-md p-6 sm:p-8">
          <h1 className="text-xl font-bold text-slate-900 dark:text-slate-100">{title}</h1>
          <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">{subtitle}</p>
          <div className="mt-6">{children}</div>
          {footer && <div className="mt-6 border-t border-slate-200 pt-4 dark:border-slate-800">{footer}</div>}
        </div>
      </main>
      <footer className="pb-6 text-center text-xs text-slate-400 dark:text-slate-500">
        © {new Date().getFullYear()} Nuavantra Tech
      </footer>
    </div>
  );
}
