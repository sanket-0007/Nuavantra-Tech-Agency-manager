import { NavLink } from "react-router-dom";
import {
  Gauge,
  Building2,
  Users,
  Megaphone,
  History,
  Settings
} from "lucide-react";
import { ROUTES } from "@/lib/routes";

interface NavSection {
  to: string;
  label: string;
  icon: typeof Gauge;
  end?: boolean;
}

const SECTIONS: NavSection[] = [
  { to: ROUTES.superAdmin, label: "Overview", icon: Gauge, end: true },
  { to: ROUTES.superAdminAgencies, label: "Agencies", icon: Building2 },
  { to: ROUTES.superAdminUsers, label: "Users", icon: Users },
  { to: ROUTES.superAdminAnnouncements, label: "Announcements", icon: Megaphone },
  { to: ROUTES.superAdminAudit, label: "Audit", icon: History },
  { to: ROUTES.superAdminSettings, label: "Settings", icon: Settings }
] as const;

/** Horizontal section nav for the Nuavantra Tech platform panel (mobile friendly). */
export function SuperAdminNav() {
  return (
    <nav
      aria-label="Platform sections"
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
    </nav>
  );
}
