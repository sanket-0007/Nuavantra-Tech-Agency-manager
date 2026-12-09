import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ListChecks, Settings2, Wrench } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { PlatformSettings } from "@/lib/types";
import {
  DashboardShell,
  LoadingBlock,
  PageError
} from "@/components/shell/DashboardShell";
import { SuperAdminNav } from "@/components/shell/SuperAdminNav";

function ToggleRow({
  title,
  desc,
  checked,
  disabled,
  onToggle
}: {
  title: string;
  desc: string;
  checked: boolean;
  disabled: boolean;
  onToggle: () => void;
}) {
  return (
    <li className="flex items-start justify-between gap-4">
      <div>
        <p className="text-sm font-medium text-slate-800 dark:text-slate-200">{title}</p>
        <p className="text-xs text-slate-500">{desc}</p>
      </div>
      <button
        role="switch"
        aria-checked={checked}
        aria-label={title}
        onClick={onToggle}
        disabled={disabled}
        className={`relative h-6 w-11 shrink-0 rounded-full transition-colors focus-ring ${
          checked ? "bg-brand-600" : "bg-slate-300 dark:bg-slate-700"
        }`}
      >
        <span
          className={`absolute top-0.5 h-5 w-5 rounded-full bg-white transition-all ${
            checked ? "left-[22px]" : "left-0.5"
          }`}
        />
      </button>
    </li>
  );
}

function LinesEditor({
  id,
  label,
  hint,
  values,
  onSave,
  saving
}: {
  id: string;
  label: string;
  hint: string;
  values: string[];
  onSave: (lines: string[]) => void;
  saving: boolean;
}) {
  const [text, setText] = useState(values.join("\n"));
  useEffect(() => {
    setText(values.join("\n"));
  }, [values]);

  const dirty = text !== values.join("\n");
  const lines = text
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSave(lines);
      }}
    >
      <Label htmlFor={id}>{label}</Label>
      <p className="mt-0.5 text-xs text-slate-500">{hint}</p>
      <textarea
        id={id}
        data-testid={id}
        className="mt-1 min-h-[120px] w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
        value={text}
        onChange={(e) => setText(e.target.value)}
        maxLength={4000}
      />
      <div className="mt-2 flex items-center gap-3">
        <Button type="submit" size="sm" variant="secondary" disabled={!dirty || saving}>
          {saving ? "Saving…" : "Save"}
        </Button>
        <span className="text-xs text-slate-400">{lines.length} items</span>
      </div>
    </form>
  );
}

export default function PlatformSettingsPage() {
  const queryClient = useQueryClient();
  const [saved, setSaved] = useState(false);
  const [bannerMessage, setBannerMessage] = useState<string | null>(null);

  const q = useQuery({
    queryKey: ["platform-settings"],
    queryFn: () => api<PlatformSettings>("/platform/settings")
  });

  const patch = useMutation({
    mutationFn: (body: Partial<PlatformSettings>) =>
      api<PlatformSettings>("/platform/settings", { method: "PATCH", body }),
    onSuccess: () => {
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
      void queryClient.invalidateQueries({ queryKey: ["platform-settings"] });
    }
  });

  if (q.isLoading) {
    return (
      <DashboardShell workspaceLabel="Nuavantra Tech platform">
        <SuperAdminNav />
        <LoadingBlock label="Loading settings…" />
      </DashboardShell>
    );
  }
  if (q.isError || !q.data) {
    return (
      <DashboardShell workspaceLabel="Nuavantra Tech platform">
        <SuperAdminNav />
        <PageError message="Could not load platform settings." onRetry={() => void q.refetch()} />
      </DashboardShell>
    );
  }

  const s = q.data;

  function toggle(key: "manualAgencyApproval" | "signupsEnabled" | "maintenanceBannerEnabled") {
    patch.mutate({ [key]: !s[key] } as Partial<PlatformSettings>);
  }

  return (
    <DashboardShell workspaceLabel="Nuavantra Tech platform">
      <SuperAdminNav />
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Platform settings</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Approval flow, signups, maintenance banner and defaults seeded into new agencies.
        </p>
      </div>

      {saved && (
        <Alert variant="success" className="mb-4">
          Saved.
        </Alert>
      )}
      {patch.isError && (
        <Alert variant="error" className="mb-4">
          Could not save changes.
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <div className="flex items-center gap-2">
            <Settings2 className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
            <CardTitle>General</CardTitle>
          </div>
          <ul className="mt-4 space-y-4">
            <ToggleRow
              title="Manual agency approval"
              desc="New agencies start as pending until you approve them."
              checked={s.manualAgencyApproval}
              disabled={patch.isPending}
              onToggle={() => toggle("manualAgencyApproval")}
            />
            <ToggleRow
              title="Allow new signups"
              desc="Turn off to close registration temporarily."
              checked={s.signupsEnabled}
              disabled={patch.isPending}
              onToggle={() => toggle("signupsEnabled")}
            />
            <ToggleRow
              title="Maintenance banner"
              desc="Show a banner inside every agency dashboard."
              checked={s.maintenanceBannerEnabled}
              disabled={patch.isPending}
              onToggle={() => toggle("maintenanceBannerEnabled")}
            />
          </ul>
          <form
            className="mt-4 space-y-2"
            onSubmit={(e) => {
              e.preventDefault();
              patch.mutate({ maintenanceBannerMessage: bannerMessage ?? s.maintenanceBannerMessage });
            }}
          >
            <Label htmlFor="banner-message">Maintenance banner message</Label>
            <Input
              id="banner-message"
              data-testid="banner-message"
              value={bannerMessage ?? s.maintenanceBannerMessage}
              onChange={(e) => setBannerMessage(e.target.value)}
              maxLength={300}
              placeholder="We're performing scheduled maintenance."
              className="mt-1"
            />
            <Button
              type="submit"
              size="sm"
              variant="secondary"
              disabled={
                patch.isPending ||
                (bannerMessage ?? s.maintenanceBannerMessage) === s.maintenanceBannerMessage
              }
            >
              Save message
            </Button>
          </form>
          <div className="mt-4">
            <Label htmlFor="usage-threshold">Usage warning threshold (%)</Label>
            <Input
              id="usage-threshold"
              type="number"
              min={1}
              max={100}
              value={s.usageWarningThresholdPct}
              disabled
              className="mt-1 w-28"
              title="Configured by backend defaults"
            />
          </div>
        </Card>

        <div className="space-y-6">
          <Card>
            <div className="flex items-center gap-2">
              <ListChecks className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
              <CardTitle>Default services</CardTitle>
            </div>
            <CardDescription>
              Seeded into every new agency&apos;s service catalog on registration.
            </CardDescription>
            <div className="mt-4">
              <LinesEditor
                id="default-services"
                label="One service per line"
                hint="Trimmed, unique, 1–160 chars each, up to 20 items."
                values={s.defaultServices ?? []}
                saving={patch.isPending}
                onSave={(lines) => patch.mutate({ defaultServices: lines })}
              />
            </div>
          </Card>

          <Card>
            <div className="flex items-center gap-2">
              <Wrench className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
              <CardTitle>Default task templates</CardTitle>
            </div>
            <CardDescription>
              Seeded into every new agency&apos;s task templates on registration.
            </CardDescription>
            <div className="mt-4">
              <LinesEditor
                id="default-templates"
                label="One template per line"
                hint="Trimmed, unique, 1–160 chars each, up to 20 items."
                values={s.defaultTemplates ?? []}
                saving={patch.isPending}
                onSave={(lines) => patch.mutate({ defaultTemplates: lines })}
              />
            </div>
          </Card>
        </div>
      </div>
    </DashboardShell>
  );
}
