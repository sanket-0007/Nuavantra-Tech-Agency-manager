import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Megaphone, Wrench, X } from "lucide-react";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";

interface NoticeItem {
  id: string;
  title: string;
  body: string;
  createdAt: string | null;
}

interface NoticesResponse {
  items: NoticeItem[];
  maintenance: { enabled: boolean; message: string };
}

/**
 * Platform-wide notices shown inside every agency dashboard: the maintenance
 * banner (platform setting) plus the latest enabled announcements. Reads only —
 * no agency data flows to the platform from here.
 */
export function PlatformNotices() {
  const [dismissed, setDismissed] = useState<Set<string>>(() => new Set());

  const q = useQuery({
    queryKey: ["platform-notices"],
    queryFn: () => api<NoticesResponse>("/announcements?limit=3"),
    staleTime: 60_000,
    retry: false
  });

  if (q.isError || !q.data) return null;

  const maintenance = q.data.maintenance;
  const showMaintenance = maintenance.enabled;
  const items = q.data.items.filter((i) => !dismissed.has(i.id));

  if (!showMaintenance && items.length === 0) return null;

  return (
    <div className="mb-6 space-y-3" data-testid="platform-notices">
      {showMaintenance && (
        <div
          role="status"
          className="flex items-start justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950/50 dark:text-amber-100"
        >
          <span className="flex items-start gap-2">
            <Wrench className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            <span>
              <strong className="font-semibold">Maintenance notice: </strong>
              {maintenance.message || "Scheduled maintenance is in progress."}
            </span>
          </span>
        </div>
      )}
      {items.map((a) => (
        <div
          key={a.id}
          role="status"
          className="flex items-start justify-between gap-3 rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 text-sm text-brand-900 dark:border-brand-800 dark:bg-brand-950/40 dark:text-brand-100"
        >
          <span className="flex min-w-0 items-start gap-2">
            <Megaphone className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            <span className="min-w-0">
              <strong className="font-semibold">{a.title}</strong>
              <span className="mt-0.5 block whitespace-pre-wrap text-brand-800/90 dark:text-brand-100/90">
                {a.body}
              </span>
              {a.createdAt && (
                <span className="mt-1 block text-xs text-brand-700/70 dark:text-brand-200/70">
                  {formatDateTime(a.createdAt)}
                </span>
              )}
            </span>
          </span>
          <button
            aria-label={`Dismiss announcement ${a.title}`}
            className="shrink-0 rounded-lg p-1.5 text-brand-700 hover:bg-brand-100 dark:text-brand-200 dark:hover:bg-brand-900/60"
            onClick={() => setDismissed((prev) => new Set(prev).add(a.id))}
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>
      ))}
    </div>
  );
}
