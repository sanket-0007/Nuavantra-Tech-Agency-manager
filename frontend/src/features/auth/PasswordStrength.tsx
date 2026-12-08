import { checkPassword } from "@/lib/password";
import { cn } from "@/lib/utils";

const BAR_COLORS = ["bg-red-500", "bg-red-500", "bg-amber-500", "bg-emerald-500", "bg-emerald-600"];

export function PasswordStrength({ password }: { password: string }) {
  const result = checkPassword(password);
  if (!password) return null;
  return (
    <div className="mt-2" data-testid="password-strength">
      <div className="flex gap-1" aria-hidden>
        {[0, 1, 2, 3].map((i) => (
          <span
            key={i}
            className={cn(
              "h-1.5 flex-1 rounded-full bg-slate-200 dark:bg-slate-700",
              i < result.score && BAR_COLORS[result.score]
            )}
          />
        ))}
      </div>
      <p
        className={cn(
          "mt-1.5 text-xs font-medium",
          result.valid
            ? "text-emerald-600 dark:text-emerald-400"
            : result.score >= 2
              ? "text-amber-600 dark:text-amber-400"
              : "text-slate-500 dark:text-slate-400"
        )}
      >
        Strength: {result.label}
      </p>
      {result.problems.length > 0 && (
        <ul className="mt-1.5 space-y-0.5 text-xs text-slate-500 dark:text-slate-400">
          {result.problems.map((p) => (
            <li key={p}>• {p}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
