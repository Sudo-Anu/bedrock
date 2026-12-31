import { Info, ShieldCheck } from "lucide-react";
import { useEffect } from "react";
import { Badge, PageHeader, Panel, PanelHeader, Select } from "@/components/ui";
import { useLocalStorage } from "@/hooks/useLocalStorage";
import { cn } from "@/lib/utils";
import { SettingsTabNav } from "./SettingsTabNav";

type ThemePreference = "light" | "dark" | "system";

interface GeneralPreferences {
  theme: ThemePreference;
  retentionDays: string;
  stripMetadata: boolean;
  confirmDestructive: boolean;
  showDemoLabels: boolean;
}

const defaults: GeneralPreferences = {
  theme: "light",
  retentionDays: "30",
  stripMetadata: true,
  confirmDestructive: true,
  showDemoLabels: true,
};

function ToggleRow({
  label,
  description,
  checked,
  onChange,
}: {
  label: string;
  description: string;
  checked: boolean;
  onChange: (value: boolean) => void;
}) {
  return (
    <div className="flex items-start justify-between gap-4 px-4 py-3">
      <div className="min-w-0">
        <div className="text-[12.5px] font-medium text-foreground">{label}</div>
        <p className="mt-0.5 text-[11.5px] text-muted">{description}</p>
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        onClick={() => onChange(!checked)}
        className={cn(
          "relative mt-0.5 inline-flex shrink-0 items-center rounded-full border transition-colors",
          checked ? "border-accent bg-accent" : "border-borderStrong bg-surfaceMuted",
        )}
        style={{ height: 18, width: 32 }}
      >
        <span
          className={cn(
            "block h-3.5 w-3.5 rounded-full bg-white shadow-sm transition-transform",
            checked ? "translate-x-[15px]" : "translate-x-[2px]",
          )}
        />
      </button>
    </div>
  );
}

export function GeneralSettingsPage() {
  const [preferences, setPreferences] = useLocalStorage<GeneralPreferences>(
    "osint.general.settings",
    defaults,
  );

  useEffect(() => {
    const root = document.documentElement;
    const apply = () => {
      const prefersDark =
        preferences.theme === "dark" ||
        (preferences.theme === "system" &&
          window.matchMedia("(prefers-color-scheme: dark)").matches);
      root.classList.toggle("dark", prefersDark);
    };
    apply();
    if (preferences.theme !== "system") return;
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, [preferences.theme]);

  function update<K extends keyof GeneralPreferences>(key: K, value: GeneralPreferences[K]) {
    setPreferences((current) => ({ ...current, [key]: value }));
  }

  return (
    <>
      <PageHeader
        title="Settings"
        description="Appearance, retention, privacy, and workspace security preferences."
      />
      <SettingsTabNav />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-4">
          <Panel>
            <PanelHeader title="Appearance" description="Theme applied to this workspace." />
            <div className="flex items-center justify-between gap-4 px-4 py-3">
              <div>
                <div className="text-[12.5px] font-medium">Theme</div>
                <p className="mt-0.5 text-[11.5px] text-muted">
                  Use a light, dark, or system-matched neutral surface palette.
                </p>
              </div>
              <Select
                value={preferences.theme}
                onChange={(event) => update("theme", event.target.value as ThemePreference)}
                aria-label="Theme preference"
                className="w-[130px]"
              >
                <option value="light">Light</option>
                <option value="dark">Dark</option>
                <option value="system">System</option>
              </Select>
            </div>
          </Panel>

          <Panel>
            <PanelHeader title="Retention & privacy" description="Data lifecycle preferences." />
            <div className="divide-y divide-border">
              <div className="flex items-center justify-between gap-4 px-4 py-3">
                <div>
                  <div className="text-[12.5px] font-medium">Retention period</div>
                  <p className="mt-0.5 text-[11.5px] text-muted">
                    Suggested age before stored investigations should be reviewed for deletion.
                  </p>
                </div>
                <Select
                  value={preferences.retentionDays}
                  onChange={(event) => update("retentionDays", event.target.value)}
                  aria-label="Retention period"
                  className="w-[130px]"
                >
                  <option value="7">7 days</option>
                  <option value="30">30 days</option>
                  <option value="90">90 days</option>
                  <option value="365">1 year</option>
                </Select>
              </div>
              <ToggleRow
                label="Strip metadata on exported copies"
                description="Default to removing embedded metadata from shareable image copies unless explicitly chosen."
                checked={preferences.stripMetadata}
                onChange={(value) => update("stripMetadata", value)}
              />
              <ToggleRow
                label="Confirm destructive actions"
                description="Require confirmation before cancelling or deleting investigation data."
                checked={preferences.confirmDestructive}
                onChange={(value) => update("confirmDestructive", value)}
              />
              <ToggleRow
                label="Show demo labels"
                description="Display clear demo markers on simulated module evidence."
                checked={preferences.showDemoLabels}
                onChange={(value) => update("showDemoLabels", value)}
              />
            </div>
          </Panel>
        </div>

        <div className="space-y-4">
          <Panel>
            <PanelHeader title="Workspace & security" description="Authentication status." />
            <div className="space-y-3 p-4 text-[12px] leading-relaxed text-muted">
              <div className="flex items-center gap-2">
                <ShieldCheck size={15} className="text-success" />
                <span className="font-medium text-foreground">Local single-user workspace</span>
                <Badge tone="neutral">MVP</Badge>
              </div>
              <p>
                Authentication, authorization, and multi-user access controls are not enabled in
                this demo build. Do not expose this instance to untrusted networks.
              </p>
              <p>API keys belong in backend environment variables or a secret manager.</p>
            </div>
          </Panel>

          <Panel className="border-info/25 bg-info-soft">
            <div className="flex items-start gap-2 p-3.5 text-[12px] leading-relaxed text-info">
              <Info size={14} className="mt-0.5 shrink-0" aria-hidden />
              <span>
                General preferences are stored locally in this browser. Retention and deletion jobs
                are not connected to backend storage yet.
              </span>
            </div>
          </Panel>
        </div>
      </div>
    </>
  );
}
