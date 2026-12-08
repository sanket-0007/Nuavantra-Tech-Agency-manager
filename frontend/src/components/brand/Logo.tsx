import { cn } from "@/lib/utils";

/**
 * Nuavantra Tech brand mark — clean wordmark + icon, light/dark variants.
 * Pure SVG so it scales, themes, and ships with zero image requests.
 */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 64 64"
      className={cn("h-9 w-9", className)}
      role="img"
      aria-label="Nuavantra Tech logo"
    >
      <rect width="64" height="64" rx="14" className="fill-brand-600" />
      <path d="M18 46V18h6.5l9.2 14.6V18H40v28h-6.4L24.3 31.2V46H18z" className="fill-white" />
      <circle cx="47.5" cy="20.5" r="4" className="fill-brand-300" />
    </svg>
  );
}

export function Logo({ className, compact = false }: { className?: string; compact?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark />
      {!compact && (
        <span className="text-lg font-extrabold tracking-tight text-slate-900 dark:text-white">
          Nuavantra&nbsp;Tech
        </span>
      )}
    </span>
  );
}
