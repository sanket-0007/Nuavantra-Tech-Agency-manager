import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { BarChart3, FileText, House, ListChecks, Users } from "lucide-react";
import { ROUTES } from "@/lib/routes";

interface Tab {
  to: string;
  label: string;
  icon: typeof House;
  end?: boolean;
}

const TABS: Tab[] = [
  { to: ROUTES.employee, label: "Home", icon: House, end: true },
  { to: ROUTES.employeeTasks, label: "Tasks", icon: ListChecks },
  { to: ROUTES.employeeClients, label: "Clients", icon: Users },
  { to: ROUTES.employeeReports, label: "Reports", icon: FileText },
  { to: ROUTES.employeeMetrics, label: "Metrics", icon: BarChart3 }
] as const;

/**
 * Mobile-first bottom tab bar for employee screens: fixed, safe-area aware,
 * big touch targets (56px rows) — brief §17 phone requirements.
 */
export function EmployeeTabBar() {
  return (
    <nav
      aria-label="Employee sections"
      className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur dark:border-slate-800 dark:bg-slate-950/95 sm:hidden"
    >
      <ul className="mx-auto flex max-w-lg">
        {TABS.map(({ to, label, icon: Icon, end }) => (
          <li key={to} className="flex-1">
            <NavLink
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex min-h-[56px] flex-col items-center justify-center gap-0.5 text-xs font-medium focus-ring ${
                  isActive
                    ? "text-brand-700 dark:text-brand-300"
                    : "text-slate-500 dark:text-slate-400"
                }`
              }
            >
              <Icon className="h-6 w-6" aria-hidden />
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** Adds bottom padding so page content clears the tab bar on phones. */
export function EmployeePage({ children }: { children: ReactNode }) {
  return (
    <div className="pb-24 sm:pb-0">
      {children}
      <EmployeeTabBar />
    </div>
  );
}
