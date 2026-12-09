import { NavLink } from "react-router-dom";
import {
  LayoutDashboard,
  Users,
  UsersRound,
  Package,
  KanbanSquare,
  ClipboardCheck,
  BarChart3,
  FileText,
  Wallet,
  History,
  Settings
} from "lucide-react";
import { ROUTES } from "@/lib/routes";

interface NavSection {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  end?: boolean;
}

const SECTIONS: NavSection[] = [
  { to: ROUTES.admin, label: "Overview", icon: LayoutDashboard, end: true },
  { to: ROUTES.adminClients, label: "Clients", icon: Users },
  { to: ROUTES.adminServices, label: "Services", icon: Package },
  { to: ROUTES.adminTasks, label: "Tasks", icon: KanbanSquare },
  { to: ROUTES.adminEmployees, label: "Team", icon: UsersRound },
  { to: ROUTES.adminApprovals, label: "Approvals", icon: ClipboardCheck },
  { to: ROUTES.adminMetrics, label: "Metrics", icon: BarChart3 },
  { to: ROUTES.adminFinance, label: "Finance", icon: Wallet },
  { to: ROUTES.adminReports, label: "Reports", icon: FileText },
  { to: ROUTES.adminAudit, label: "Audit", icon: History }
] as const;

const SOON = [{ label: "Settings", icon: Settings }] as const;

/** Horizontal section nav for the agency admin area (mobile friendly). */
export function AdminNav() {
  return (
    <nav
      aria-label="Admin sections"
      className="mb-6 flex gap-1 overflow-x-auto border-b border-slate-200 pb-px dark:border-slate-800"
    >
      {SECTIONS.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) =>
            `flex shrink-0 items-center gap-2 rounded-t-lg px-4 py-2.5 text-sm font-medium focus-ring ${
              isActive
                ? "border-b-2 border-brand-600 text-brand-700 dark:text-brand-300"
                : "text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200"
            }`
          }
        >
          <Icon className="h-4 w-4" aria-hidden />
          {label}
        </NavLink>
      ))}
      {SOON.map(({ label, icon: Icon }) => (
        <span
          key={label}
          title="Arriving in a later batch of this phase"
          className="flex shrink-0 cursor-not-allowed items-center gap-2 rounded-t-lg px-4 py-2.5 text-sm font-medium text-slate-300 dark:text-slate-600"
        >
          <Icon className="h-4 w-4" aria-hidden />
          {label}
          <span className="rounded bg-slate-100 px-1 py-0.5 text-[10px] uppercase dark:bg-slate-800">
            soon
          </span>
        </span>
      ))}
    </nav>
  );
}
