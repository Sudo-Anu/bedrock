import {
  Activity,
  ArrowRight,
  Boxes,
  CheckCircle2,
  CircleDot,
  FileText,
  Plus,
  Radar,
} from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Badge,
  Button,
  ConfidenceMeter,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Panel,
  PanelHeader,
  Skeleton,
  StatusBadge,
} from "@/components/ui";
import { InputTypeIcon } from "@/components/InputTypeIcon";
import {
  isModuleEnabled,
  useGeneralPreferences,
  useModuleOverrides,
} from "@/hooks/usePreferences";
import { api } from "@/lib/api";
import { formatDateTime, inputTypeLabel, relativeTime } from "@/lib/utils";
import type { Investigation, InvestigationEvent, ModuleInfo } from "@/types/api";

interface ActivityEntry {
  event: InvestigationEvent;
  investigation: Investigation;
}

export function OverviewPage() {
  const navigate = useNavigate();
  const [preferences] = useGeneralPreferences();
  const [moduleOverrides] = useModuleOverrides();
  const showDemoLabels = preferences.showDemoLabels;
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [modules, setModules] = useState<ModuleInfo[]>([]);
  const [activity, setActivity] = useState<ActivityEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setError(null);
    setLoading(true);
    try {
      const [items, moduleItems] = await Promise.all([
        api.listInvestigations(),
        api.listModules(),
      ]);
      setInvestigations(items);
      setModules(moduleItems);

      const recent = items.slice(0, 5);
      const results = await Promise.allSettled(
        recent.map(async (investigation) => ({
          investigation,
          events: await api.getEvents(investigation.id),
        })),
      );
      const entries: ActivityEntry[] = [];
      results.forEach((result) => {
        if (result.status === "fulfilled") {
          result.value.events.slice(-5).forEach((event) => {
            entries.push({ event, investigation: result.value.investigation });
          });
        }
      });
      entries.sort(
        (a, b) => new Date(b.event.timestamp).getTime() - new Date(a.event.timestamp).getTime(),
      );
      setActivity(entries.slice(0, 8));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load overview.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  const summary = useMemo(() => {
    const active = investigations.filter((i) => i.status === "pending" || i.status === "running");
    const completed = investigations.filter((i) => i.status === "completed");
    const evidence = investigations.reduce((sum, i) => sum + (i.evidence_count ?? 0), 0);
    const available = modules.filter((m) => isModuleEnabled(m, moduleOverrides)).length;
    return { active: active.length, completed: completed.length, evidence, available };
  }, [investigations, modules, moduleOverrides]);

  const hasData = investigations.length > 0;

  return (
    <>
      <PageHeader
        title="Overview"
        description="Workspace activity, recent investigations, and module availability."
        actions={
          <Button variant="primary" onClick={() => navigate("/investigations/new")}>
            <Plus size={14} aria-hidden />
            New investigation
          </Button>
        }
      />

      {error ? (
        <ErrorBanner message={error} onRetry={() => void load()} className="mb-4" />
      ) : null}

      <div className="mb-5 grid grid-cols-2 overflow-hidden rounded-md border border-border bg-surface shadow-panel sm:grid-cols-4">
        <SummaryCell
          label="Open investigations"
          value={summary.active}
          loading={loading}
          icon={<CircleDot size={14} className="text-accent" />}
          className="border-r border-b border-border sm:border-b-0"
        />
        <SummaryCell
          label="Completed"
          value={summary.completed}
          loading={loading}
          icon={<CheckCircle2 size={14} className="text-success" />}
          className="border-b border-border sm:border-b-0 sm:border-r"
        />
        <SummaryCell
          label="Evidence items"
          value={summary.evidence}
          loading={loading}
          icon={<FileText size={14} className="text-muted" />}
          className="border-r border-border sm:border-b-0"
        />
        <SummaryCell
          label="Modules available"
          value={summary.available}
          loading={loading}
          icon={<Boxes size={14} className="text-muted" />}
        />
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0 space-y-5">
          <Panel>
            <PanelHeader
              title="Recent investigations"
              description="Latest submitted inputs and their execution status."
              actions={
                <Link
                  to="/investigations"
                  className="inline-flex items-center gap-1 text-[12px] font-medium text-accent hover:underline"
                >
                  View all
                  <ArrowRight size={13} aria-hidden />
                </Link>
              }
            />
            {loading ? (
              <div className="space-y-2 p-4">
                <Skeleton className="h-8 w-full" />
                <Skeleton className="h-8 w-full" />
                <Skeleton className="h-8 w-full" />
              </div>
            ) : !hasData ? (
              <EmptyState
                icon={<Radar size={16} />}
                title="No investigations yet"
                description="Start with an email, domain, username, phone number, or image reference. Only relevant modules will run."
                action={
                  <Button variant="primary" onClick={() => navigate("/investigations/new")}>
                    <Plus size={14} aria-hidden />
                    New investigation
                  </Button>
                }
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse">
                  <thead>
                    <tr>
                      <th className="table-header">Input</th>
                      <th className="table-header">Type</th>
                      <th className="table-header">Status</th>
                      <th className="table-header">Findings</th>
                      <th className="table-header">Confidence</th>
                      <th className="table-header">Created</th>
                    </tr>
                  </thead>
                  <tbody>
                    {investigations.slice(0, 6).map((item) => (
                      <tr
                        key={item.id}
                        className="cursor-pointer transition-colors hover:bg-surfaceMuted/50"
                        onClick={() => navigate(`/investigations/${item.id}`)}
                      >
                        <td className="table-cell max-w-[260px]">
                          <Link
                            to={`/investigations/${item.id}`}
                            className="flex items-center gap-2 font-medium text-foreground hover:text-accent"
                            onClick={(event) => event.stopPropagation()}
                          >
                            <InputTypeIcon type={item.input_type} className="text-muted" />
                            <span className="truncate font-mono text-[12px]">{item.value}</span>
                          </Link>
                        </td>
                        <td className="table-cell text-muted">
                          {inputTypeLabel(item.input_type)}
                        </td>
                        <td className="table-cell">
                          <StatusBadge status={item.status} kind="investigation" />
                        </td>
                        <td className="table-cell tabular font-mono text-[12px]">
                          {item.evidence_count ?? 0}
                        </td>
                        <td className="table-cell">
                          <ConfidenceMeter value={item.overall_confidence} />
                        </td>
                        <td className="table-cell whitespace-nowrap text-muted">
                          {formatDateTime(item.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel>
            <PanelHeader
              title="Recent activity"
              description="Execution events from the latest investigations."
            />
            {loading ? (
              <div className="space-y-2 p-4">
                <Skeleton className="h-6 w-3/4" />
                <Skeleton className="h-6 w-2/3" />
                <Skeleton className="h-6 w-4/5" />
              </div>
            ) : activity.length === 0 ? (
              <EmptyState
                icon={<Activity size={16} />}
                title="No activity yet"
                description="Execution events will appear here when investigations run."
              />
            ) : (
              <ol className="divide-y divide-border">
                {activity.map(({ event, investigation }) => (
                  <li key={`${event.investigation_id}-${event.id}`} className="flex items-start gap-3 px-4 py-2.5">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-borderStrong" />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <p className="text-[12.5px] text-foreground">{event.message}</p>
                        <span
                          className="shrink-0 text-[11px] text-muted"
                          title={formatDateTime(event.timestamp)}
                        >
                          {relativeTime(event.timestamp)}
                        </span>
                      </div>
                      <Link
                        to={`/investigations/${investigation.id}`}
                        className="mt-0.5 inline-flex items-center gap-1 font-mono text-[11px] text-muted hover:text-accent"
                      >
                        <InputTypeIcon type={investigation.input_type} size={11} />
                        {investigation.value}
                      </Link>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </Panel>
        </div>

        <div className="space-y-5">
          <Panel>
            <PanelHeader title="Module health" description="Registered intelligence modules." />
            <div className="divide-y divide-border">
              {loading
                ? Array.from({ length: 5 }).map((_, index) => (
                    <div key={index} className="px-4 py-2.5">
                      <Skeleton className="h-4 w-1/2" />
                    </div>
                  ))
                : modules.slice(0, 8).map((module) => {
                    const enabled = isModuleEnabled(module, moduleOverrides);
                    return (
                      <div
                        key={module.name}
                        className="flex items-start justify-between gap-3 px-4 py-2.5"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span
                              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                                !enabled
                                  ? "bg-muted"
                                  : module.configured === false
                                    ? "bg-warning"
                                    : "bg-success"
                              }`}
                            />
                            <span className="truncate font-mono text-[12px] text-foreground">
                              {module.name}
                            </span>
                          </div>
                          <div className="mt-0.5 truncate text-[11px] text-muted">
                            {module.description}
                          </div>
                        </div>
                        {!enabled ? (
                          <Badge tone="neutral" className="shrink-0">
                            disabled
                          </Badge>
                        ) : module.demo ? (
                          showDemoLabels ? (
                            <Badge tone="neutral" className="shrink-0 font-mono">
                              demo
                            </Badge>
                          ) : null
                        ) : module.configured === false ? (
                          <Badge tone="warning" className="shrink-0">
                            unconfigured
                          </Badge>
                        ) : (
                          <Badge tone="accent" className="shrink-0">
                            public
                          </Badge>
                        )}
                      </div>
                    );
                  })}
              {!loading && modules.length === 0 ? (
                <EmptyState title="No modules registered" />
              ) : null}
            </div>
            <div className="border-t border-border px-4 py-2.5">
              <Link
                to="/settings/modules"
                className="inline-flex items-center gap-1 text-[12px] font-medium text-accent hover:underline"
              >
                Module settings
                <ArrowRight size={13} aria-hidden />
              </Link>
            </div>
          </Panel>

          <Panel className="p-4">
            <div className="mb-2 flex items-center gap-2">
              <Radar size={14} className="text-muted" />
              <h2 className="text-[13px] font-semibold">Scope note</h2>
            </div>
            <p className="text-[12px] leading-relaxed text-muted">
              Email resolvers query public provider interfaces; other modules in this build return
              simulated demo evidence. Findings are evidence-backed observations, never confirmed
              identities. A matching username or display name does not prove two profiles belong
              to the same person.
            </p>
          </Panel>
        </div>
      </div>
    </>
  );
}

function SummaryCell({
  label,
  value,
  loading,
  icon,
  className,
}: {
  label: string;
  value: number;
  loading: boolean;
  icon: ReactNode;
  className?: string;
}) {
  return (
    <div className={`flex flex-col gap-1.5 px-4 py-3 ${className ?? ""}`}>

      <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wide text-muted">
        {icon}
        {label}
      </div>
      {loading ? (
        <Skeleton className="h-6 w-12" />
      ) : (
        <div className="tabular text-[20px] font-semibold leading-none text-foreground">{value}</div>
      )}
    </div>
  );
}
