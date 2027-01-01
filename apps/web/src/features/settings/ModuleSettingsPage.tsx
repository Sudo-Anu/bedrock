import { Info, SlidersHorizontal } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Panel,
  PanelHeader,
  Skeleton,
} from "@/components/ui";
import {
  isModuleEnabled,
  useGeneralPreferences,
  useModuleOverrides,
} from "@/hooks/usePreferences";
import { api } from "@/lib/api";
import { cn, humanizeKey, inputTypeLabel } from "@/lib/utils";
import type { ModuleInfo } from "@/types/api";
import { SettingsTabNav } from "./SettingsTabNav";

export function ModuleSettingsPage() {
  const [modules, setModules] = useState<ModuleInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [enabledOverrides, setEnabledOverrides] = useModuleOverrides();
  const [preferences] = useGeneralPreferences();
  const showDemoLabels = preferences.showDemoLabels;

  async function load() {
    setError(null);
    setLoading(true);
    try {
      setModules(await api.listModules());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load modules.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  const categories = useMemo(() => {
    const map = new Map<string, ModuleInfo[]>();
    modules.forEach((module) => {
      const list = map.get(module.category) ?? [];
      list.push(module);
      map.set(module.category, list);
    });
    return Array.from(map.entries()).sort((a, b) => a[0].localeCompare(b[0]));
  }, [modules]);

  const enabledCount = modules.filter((m) => isModuleEnabled(m, enabledOverrides)).length;

  function isEnabled(module: ModuleInfo) {
    return isModuleEnabled(module, enabledOverrides);
  }

  function toggle(module: ModuleInfo) {
    if (!module.enabled) return;
    const next = !isEnabled(module);
    setEnabledOverrides((current) => {
      const updated = { ...current };
      if (next === module.enabled) delete updated[module.name];
      else updated[module.name] = next;
      return updated;
    });
  }

  return (
    <>
      <PageHeader
        title="Settings"
        description="Module registry, provider configuration, and execution limits."
      />
      <SettingsTabNav />

      {error ? <ErrorBanner message={error} onRetry={() => void load()} className="mb-4" /> : null}

      <div className="mb-4 flex items-start gap-2 rounded-md border border-info/25 bg-info-soft px-3 py-2 text-[12px] text-info">
        <Info size={14} className="mt-0.5 shrink-0" aria-hidden />
        <span>
          Email resolvers query public Gravatar, GitHub, and OpenPGP interfaces, and identity
          discovery uses documented public search/platform APIs with per-provider status reporting.
          Remaining modules return clearly labelled demo output. Interface toggles are stored
          locally in this browser, do not modify the backend registry, and are respected when
          planning new investigations.
        </span>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
        <Panel className="min-w-0">
          <PanelHeader
            title="Registered modules"
            description="Discovered from the backend module registry."
            actions={
              <Badge tone="accent">
                {enabledCount} / {modules.length || 0} enabled
              </Badge>
            }
          />
          {loading ? (
            <div className="space-y-2 p-4">
              {Array.from({ length: 6 }).map((_, index) => (
                <Skeleton key={index} className="h-10 w-full" />
              ))}
            </div>
          ) : modules.length === 0 ? (
            <EmptyState
              icon={<SlidersHorizontal size={16} />}
              title="No modules registered"
              description="The backend registry returned no intelligence modules."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse">
                <thead>
                  <tr>
                    <th className="table-header">Module</th>
                    <th className="table-header">Input types</th>
                    <th className="table-header">Cost</th>
                    <th className="table-header">Health</th>
                    <th className="table-header text-right">Enabled</th>
                  </tr>
                </thead>
                {categories.map(([category, items]) => (
                  <tbody key={category}>
                    <tr>
                      <td colSpan={5} className="border-b border-border bg-surfaceMuted/50 px-3 py-1.5">
                        <span className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                          {humanizeKey(category)}
                        </span>
                      </td>
                    </tr>
                    {items.map((module) => {
                      const enabled = isEnabled(module);
                      return (
                        <tr key={module.name} className="hover:bg-surfaceMuted/30">
                          <td className="table-cell">
                            <div className="flex items-center gap-2">
                              <span className="font-mono text-[12px] text-foreground">
                                {module.name}
                              </span>
                              {module.demo ? (
                                showDemoLabels ? (
                                  <Badge tone="neutral" className="font-mono">
                                    demo
                                  </Badge>
                                ) : null
                              ) : module.configured === false ? (
                                <Badge tone="warning">unconfigured</Badge>
                              ) : (
                                <Badge tone="accent">public</Badge>
                              )}
                            </div>
                            <div className="mt-0.5 max-w-[360px] text-[11.5px] text-muted">
                              {module.description}
                            </div>
                          </td>
                          <td className="table-cell">
                            <span className="flex flex-wrap gap-1">
                              {module.supported_input_types.map((type) => (
                                <Badge key={type} tone="neutral">
                                  {inputTypeLabel(type)}
                                </Badge>
                              ))}
                            </span>
                          </td>
                          <td className="table-cell whitespace-nowrap text-[12px] capitalize text-muted">
                            {module.cost}
                          </td>
                          <td className="table-cell whitespace-nowrap">
                            <Badge
                              tone={
                                !enabled
                                  ? "neutral"
                                  : module.configured === false
                                    ? "warning"
                                    : "success"
                              }
                            >
                              {!enabled
                                ? "Disabled"
                                : module.configured === false
                                  ? "Unconfigured"
                                  : "Operational"}
                            </Badge>
                          </td>
                          <td className="table-cell text-right">
                            <button
                              type="button"
                              role="switch"
                              aria-checked={enabled}
                              aria-label={`${enabled ? "Disable" : "Enable"} ${module.name}`}
                              title={
                                module.enabled
                                  ? undefined
                                  : "Disabled by backend configuration"
                              }
                              disabled={!module.enabled}
                              onClick={() => toggle(module)}
                              className={cn(
                                "relative inline-flex h-[18px] w-8 items-center rounded-full border transition-colors disabled:cursor-not-allowed disabled:opacity-50",
                                enabled
                                  ? "border-accent bg-accent"
                                  : "border-borderStrong bg-surfaceMuted",
                              )}
                            >
                              <span
                                className={cn(
                                  "block h-3.5 w-3.5 rounded-full bg-white shadow-sm transition-transform",
                                  enabled ? "translate-x-[15px]" : "translate-x-[2px]",
                                )}
                              />
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                ))}
              </table>
            </div>
          )}
        </Panel>

        <div className="space-y-4">
          <Panel>
            <PanelHeader title="Provider configuration" description="External source credentials." />
            <div className="space-y-2 p-4 text-[12px] leading-relaxed text-muted">
              <p>
                Email resolvers read configuration from the backend environment. Secrets are never
                exposed to the frontend. The optional breach metadata adapter stays skipped unless
                explicitly enabled and configured.
              </p>
              <ul className="space-y-1.5 rounded border border-border bg-surfaceMuted/40 p-2.5 font-mono text-[11px]">
                <li>EMAIL_GRAVATAR_ENABLED</li>
                <li>EMAIL_GITHUB_ENABLED / GITHUB_TOKEN</li>
                <li>EMAIL_PGP_ENABLED</li>
                <li>EMAIL_BREACH_METADATA_ENABLED</li>
                <li>BREACH_PROVIDER_API_KEY / BREACH_PROVIDER_URL</li>
                <li>IDENTITY_SEARCH_PROVIDERS / IDENTITY_ENABLED_PLATFORMS</li>
                <li>IDENTITY_BRAVE_SEARCH_API_KEY</li>
                <li>IDENTITY_GOOGLE_SEARCH_API_KEY / IDENTITY_GOOGLE_SEARCH_ENGINE_ID</li>
                <li>IDENTITY_YOUTUBE_API_KEY</li>
              </ul>
              <p>
                Unconfigured identity providers report a clear unconfigured status instead of
                failing the investigation. Remaining non-email input types use clearly labelled demo
                modules and require no credentials.
              </p>
            </div>
          </Panel>

          <Panel>
            <PanelHeader title="Execution limits" description="Shared orchestrator controls." />
            <div className="space-y-2 p-4 text-[12px] text-muted">
              <p>
                Concurrency, timeout, and rate-limit policies are enforced centrally by the
                orchestrator, not by individual interface controls.
              </p>
              <ul className="space-y-1.5 rounded border border-border bg-surfaceMuted/40 p-2.5 font-mono text-[11px]">
                <li>MODULE_TIMEOUT_SECONDS</li>
                <li>MAX_CONCURRENT_MODULES</li>
                <li>MAX_CONCURRENT_INVESTIGATIONS</li>
                <li>EMAIL_HTTP_TIMEOUT_SECONDS / EMAIL_MAX_RETRIES</li>
                <li>EMAIL_CACHE_TTL_SECONDS</li>
                <li>IDENTITY_MAX_QUERIES_PER_INVESTIGATION / IDENTITY_MAX_PROFILE_FETCHES</li>
                <li>IDENTITY_MAX_PIVOT_DEPTH / IDENTITY_MAX_PIVOTS_PER_INVESTIGATION</li>
                <li>IDENTITY_CACHE_TTL_SECONDS / IDENTITY_PROVIDER_MIN_INTERVAL</li>
                <li>DATABASE_PATH</li>
              </ul>
              <p>Configure these values in the backend environment.</p>
            </div>
          </Panel>
        </div>
      </div>
    </>
  );
}
