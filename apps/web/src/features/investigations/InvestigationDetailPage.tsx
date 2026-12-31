import {
  AlertTriangle,
  ArrowLeft,
  Ban,
  Clock,
  Download,
  FileSearch,
  Info,
  ListTree,
  RefreshCw,
  Search,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Badge,
  Button,
  ConfidenceMeter,
  EmptyState,
  ErrorBanner,
  KeyValue,
  Panel,
  PanelHeader,
  Select,
  Skeleton,
  StatusBadge,
  Tabs,
} from "@/components/ui";
import { InputTypeIcon } from "@/components/InputTypeIcon";
import { api } from "@/lib/api";
import {
  cn,
  downloadJson,
  formatConfidence,
  formatDateTime,
  formatDuration,
  formatTime,
  humanizeKey,
  inputTypeLabel,
  isActiveStatus,
  relativeTime,
} from "@/lib/utils";
import type {
  EvidenceItem,
  Investigation,
  InvestigationEvent,
  ModuleRun,
  Report,
} from "@/types/api";

type DetailTab = "findings" | "entities" | "modules" | "events";

function findingKey(item: EvidenceItem) {
  return `${item.evidence_type}|${item.source}|${item.value}`;
}

function verificationTone(status: string): "success" | "accent" | "warning" | "neutral" {
  if (status === "verified" || status === "observed") return "success";
  if (status === "single_source") return "accent";
  if (status === "reported" || status === "inferred" || status === "unverified") return "warning";
  return "neutral";
}

export function InvestigationDetailPage() {
  const { id = "" } = useParams();
  const [investigation, setInvestigation] = useState<Investigation | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [events, setEvents] = useState<InvestigationEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [tab, setTab] = useState<DetailTab>("findings");
  const [findingQuery, setFindingQuery] = useState("");
  const [verificationFilter, setVerificationFilter] = useState("all");
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    let active = true;
    if (timerRef.current) window.clearTimeout(timerRef.current);

    async function load(initial: boolean) {
      try {
        const [inv, eventsItems, rep] = await Promise.all([
          api.getInvestigation(id),
          api.getEvents(id),
          api.getResults(id),
        ]);
        if (!active) return;
        setInvestigation(inv);
        setEvents(eventsItems);
        setReport(rep);
        setError(null);
        setLoading(false);
        if (isActiveStatus(inv.status)) {
          timerRef.current = window.setTimeout(() => void load(false), 650);
        }
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load investigation.");
        setLoading(false);
        if (initial) return;
      }
    }

    if (id) void load(true);
    return () => {
      active = false;
      if (timerRef.current) window.clearTimeout(timerRef.current);
    };
  }, [id, reloadKey]);

  const findings = report?.findings ?? [];
  const entities = report?.entities ?? [];
  const relationships = report?.relationships ?? [];
  const runs: ModuleRun[] = investigation?.module_runs ?? report?.module_runs ?? [];

  const filteredFindings = useMemo(() => {
    const needle = findingQuery.trim().toLowerCase();
    return findings.filter((item) => {
      if (verificationFilter !== "all" && item.verification_status !== verificationFilter) {
        return false;
      }
      if (!needle) return true;
      return (
        item.value.toLowerCase().includes(needle) ||
        item.source.toLowerCase().includes(needle) ||
        item.evidence_type.toLowerCase().includes(needle)
      );
    });
  }, [findings, findingQuery, verificationFilter]);

  const grouped = useMemo(() => {
    const map = new Map<string, EvidenceItem[]>();
    filteredFindings.forEach((item) => {
      const list = map.get(item.evidence_type) ?? [];
      list.push(item);
      map.set(item.evidence_type, list);
    });
    return Array.from(map.entries()).sort((a, b) => a[0].localeCompare(b[0]));
  }, [filteredFindings]);

  const selected = useMemo(
    () => findings.find((item) => findingKey(item) === selectedKey) ?? null,
    [findings, selectedKey],
  );

  useEffect(() => {
    if (findings.length === 0) {
      setSelectedKey(null);
      return;
    }
    if (!selectedKey || !findings.some((item) => findingKey(item) === selectedKey)) {
      setSelectedKey(findingKey(findings[0]));
    }
  }, [findings, selectedKey]);

  const active = investigation ? isActiveStatus(investigation.status) : false;
  const finishedRuns = runs.filter((run) => !["pending", "running"].includes(run.status)).length;
  const failedRuns = runs.filter((run) =>
    ["failed", "timeout", "unavailable", "rate_limited"].includes(run.status),
  );

  async function handleCancel() {
    if (!investigation) return;
    setCancelling(true);
    setActionError(null);
    try {
      await api.cancelInvestigation(investigation.id);
      setReloadKey((key) => key + 1);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not cancel investigation.");
    } finally {
      setCancelling(false);
    }
  }

  async function handleRefresh() {
    if (!investigation) return;
    setRefreshing(true);
    setActionError(null);
    try {
      await api.refreshInvestigation(investigation.id, []);
      setReport(null);
      setReloadKey((key) => key + 1);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not refresh investigation.");
    } finally {
      setRefreshing(false);
    }
  }

  async function handleExport() {
    if (!investigation) return;
    setExporting(true);
    setActionError(null);
    try {
      const data = await api.getResults(investigation.id);
      downloadJson(`investigation-${investigation.id.slice(0, 8)}.json`, data);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not export report.");
    } finally {
      setExporting(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-5 w-28" />
        <Skeleton className="h-10 w-2/3" />
        <div className="grid gap-4 xl:grid-cols-[250px_minmax(0,1fr)_330px]">
          <Skeleton className="h-72 w-full" />
          <Skeleton className="h-96 w-full" />
          <Skeleton className="h-80 w-full" />
        </div>
      </div>
    );
  }

  if (error || !investigation) {
    return (
      <Panel className="mx-auto mt-6 max-w-xl">
        <EmptyState
          title="Investigation unavailable"
          description={error ?? "This investigation could not be found."}
          action={
            <Link to="/investigations" className="text-[13px] font-medium text-accent hover:underline">
              Back to investigations
            </Link>
          }
        />
      </Panel>
    );
  }

  const detailTabs = [
    { value: "findings", label: "Findings", count: findings.length },
    { value: "entities", label: "Entities", count: entities.length },
    { value: "modules", label: "Modules", count: runs.length },
    { value: "events", label: "Events", count: events.length },
  ];

  return (
    <>
      <Link
        to="/investigations"
        className="mb-3 inline-flex items-center gap-1 text-[12px] font-medium text-muted hover:text-foreground"
      >
        <ArrowLeft size={13} aria-hidden />
        Investigations
      </Link>

      <div className="mb-4 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-border bg-surface text-muted">
              <InputTypeIcon type={investigation.input_type} size={16} />
            </span>
            <h1 className="min-w-0 break-all font-mono text-[20px] font-semibold leading-tight tracking-[-0.01em]">
              {investigation.value}
            </h1>
            <StatusBadge status={investigation.status} kind="investigation" />
            {investigation.status === "partial" ? (
              <Badge tone="warning">Partial results</Badge>
            ) : null}
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 pl-[42px] text-[12px] text-muted">
            <span>{inputTypeLabel(investigation.input_type)}</span>
            <span aria-hidden>·</span>
            <span className="capitalize">{investigation.mode} mode</span>
            <span aria-hidden>·</span>
            <span>Created {formatDateTime(investigation.created_at)}</span>
            <span aria-hidden>·</span>
            <span className="font-mono" title={investigation.id}>
              {investigation.id.slice(0, 8)}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" onClick={() => void handleExport()} disabled={exporting}>
            <Download size={14} aria-hidden />
            {exporting ? "Exporting…" : "Export JSON"}
          </Button>
        </div>
      </div>

      {actionError ? (
        <ErrorBanner message={actionError} className="mb-4" />
      ) : null}

      <div className="mb-4 flex flex-wrap items-center gap-3 rounded-md border border-border bg-surface px-3.5 py-2.5 shadow-panel">
        <div className="flex items-center gap-2 text-[12px]">
          <span className="font-medium text-foreground">Module execution</span>
          <span className="text-muted">
            {finishedRuns} of {runs.length} finished
          </span>
        </div>
        <div className="flex min-w-[140px] flex-1 flex-wrap items-center gap-1.5">
          {runs.map((run) => (
            <span
              key={run.id}
              title={`${run.module}: ${run.status}`}
              className={cn(
                "h-1.5 min-w-[18px] flex-1 rounded-full",
                run.status === "completed" && "bg-success",
                run.status === "no_results" && "bg-borderStrong",
                run.status === "running" && "animate-pulse bg-accent",
                run.status === "pending" && "bg-surfaceMuted",
                ["failed", "timeout", "unavailable"].includes(run.status) && "bg-danger",
                ["rate_limited", "skipped"].includes(run.status) && "bg-warning",
              )}
            />
          ))}
        </div>
        {investigation.completed_at ? (
          <span className="flex items-center gap-1 text-[11px] text-muted">
            <Clock size={12} aria-hidden />
            Completed {relativeTime(investigation.completed_at)}
          </span>
        ) : null}
      </div>

      {failedRuns.length > 0 && findings.length > 0 ? (
        <div className="mb-4 flex items-start gap-2 rounded-md border border-warning/25 bg-warning-soft px-3 py-2 text-[12px] text-warning">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" aria-hidden />
          <span>
            {failedRuns.length} module{failedRuns.length === 1 ? "" : "s"} did not complete
            normally ({failedRuns.map((run) => run.module).join(", ")}). Displayed evidence is
            partial and retains its original source attribution.
          </span>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[250px_minmax(0,1fr)_330px]">
        <div className="space-y-4">
          <Panel>
            <PanelHeader title="Execution" />
            <dl className="divide-y divide-border px-3.5 py-1">
              <KeyValue label="Input type">{inputTypeLabel(investigation.input_type)}</KeyValue>
              <KeyValue label="Mode">
                <span className="capitalize">{investigation.mode}</span>
              </KeyValue>
              <KeyValue label="Findings">
                <span className="tabular font-mono">{findings.length}</span>
              </KeyValue>
              <KeyValue label="Confidence">
                <ConfidenceMeter value={report?.summary?.overall_confidence ?? 0} />
              </KeyValue>
              <KeyValue label="Started">{formatDateTime(investigation.started_at)}</KeyValue>
              <KeyValue label="Completed">{formatDateTime(investigation.completed_at)}</KeyValue>
            </dl>
            <div className="flex items-center gap-2 border-t border-border p-3">
              {active ? (
                <Button
                  variant="danger"
                  size="sm"
                  className="flex-1"
                  disabled={cancelling}
                  onClick={() => void handleCancel()}
                >
                  <Ban size={13} aria-hidden />
                  {cancelling ? "Cancelling…" : "Cancel run"}
                </Button>
              ) : (
                <Button
                  variant="secondary"
                  size="sm"
                  className="flex-1"
                  disabled={refreshing}
                  onClick={() => void handleRefresh()}
                >
                  <RefreshCw size={13} className={refreshing ? "animate-spin" : undefined} aria-hidden />
                  {refreshing ? "Refreshing…" : "Refresh results"}
                </Button>
              )}
            </div>
          </Panel>

          <Panel>
            <PanelHeader
              title="Selected modules"
              description={`${investigation.selected_modules.length} module${investigation.selected_modules.length === 1 ? "" : "s"}`}
            />
            <ul className="divide-y divide-border">
              {runs.length === 0
                ? investigation.selected_modules.map((name) => (
                    <li key={name} className="px-3.5 py-2">
                      <span className="font-mono text-[12px]">{name}</span>
                    </li>
                  ))
                : runs.map((run) => (
                    <li key={run.id} className="px-3.5 py-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-mono text-[12px] text-foreground">
                          {run.module}
                        </span>
                        <StatusBadge status={run.status} />
                      </div>
                      <div className="mt-1 flex items-center justify-between gap-2 text-[11px] text-muted">
                        <span className="truncate">
                          {run.summary || run.error_code || "Awaiting execution"}
                        </span>
                        {run.duration_ms ? (
                          <span className="tabular shrink-0 font-mono">
                            {formatDuration(run.duration_ms)}
                          </span>
                        ) : null}
                      </div>
                    </li>
                  ))}
            </ul>
          </Panel>

          {investigation.error ? (
            <Panel className="border-danger/25 p-3 text-[12px] text-danger">
              {investigation.error}
            </Panel>
          ) : null}
        </div>

        <Panel className="min-w-0 self-start">
          <Tabs
            tabs={detailTabs}
            value={tab}
            onChange={(value) => setTab(value as DetailTab)}
            className="px-3"
          />

          {tab === "findings" ? (
            <>
              <div className="flex flex-wrap items-center gap-2 border-b border-border p-3">
                <div className="relative min-w-[160px] flex-1">
                  <Search
                    size={13}
                    className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted"
                    aria-hidden
                  />
                  <input
                    value={findingQuery}
                    onChange={(event) => setFindingQuery(event.target.value)}
                    placeholder="Filter findings by value, source, or type…"
                    aria-label="Filter findings"
                    className="h-8 w-full rounded border border-border bg-surface pl-8 pr-2.5 text-[12.5px] placeholder:text-muted/80 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
                  />
                </div>
                <Select
                  value={verificationFilter}
                  onChange={(event) => setVerificationFilter(event.target.value)}
                  aria-label="Filter by verification status"
                  className="w-[150px]"
                >
                  <option value="all">All verification</option>
                  <option value="observed">Observed</option>
                  <option value="verified">Verified</option>
                  <option value="reported">Reported</option>
                  <option value="single_source">Single source</option>
                  <option value="inferred">Inferred</option>
                  <option value="unverified">Unverified</option>
                </Select>
              </div>

              {findings.length === 0 ? (
                active ? (
                  <div className="space-y-3 p-4">
                    <div className="flex items-center gap-2 text-[12px] text-muted">
                      <RefreshCw size={13} className="animate-spin" aria-hidden />
                      Modules are running. Evidence will appear as results are aggregated.
                    </div>
                    <Skeleton className="h-9 w-full" />
                    <Skeleton className="h-9 w-full" />
                    <Skeleton className="h-9 w-4/5" />
                  </div>
                ) : (
                  <EmptyState
                    icon={<FileSearch size={16} />}
                    title={
                      investigation.status === "cancelled"
                        ? "Investigation cancelled"
                        : investigation.status === "failed"
                          ? "Investigation failed"
                          : "No evidence returned"
                    }
                    description={
                      investigation.status === "cancelled"
                        ? "Execution stopped before completion. No partial evidence was stored."
                        : investigation.status === "failed"
                          ? "None of the selected modules completed successfully."
                          : "The selected modules completed without returning evidence."
                    }
                  />
                )
              ) : filteredFindings.length === 0 ? (
                <EmptyState
                  icon={<Search size={16} />}
                  title="No findings match filters"
                  description="Clear or adjust the finding filters to see evidence."
                  action={
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => {
                        setFindingQuery("");
                        setVerificationFilter("all");
                      }}
                    >
                      Clear filters
                    </Button>
                  }
                />
              ) : (
                <div>
                  {grouped.map(([evidenceType, items]) => (
                    <div key={evidenceType}>
                      <div className="flex items-center justify-between border-b border-border bg-surfaceMuted/50 px-3 py-1.5">
                        <span className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                          {humanizeKey(evidenceType)}
                        </span>
                        <span className="tabular font-mono text-[10px] text-muted">{items.length}</span>
                      </div>
                      <ul className="divide-y divide-border">
                        {items.map((item) => {
                          const key = findingKey(item);
                          const isSelected = key === selectedKey;
                          return (
                            <li key={key}>
                              <button
                                type="button"
                                onClick={() => setSelectedKey(key)}
                                className={cn(
                                  "relative flex w-full items-center gap-3 px-3 py-2.5 text-left transition-colors",
                                  isSelected
                                    ? "bg-accent-soft/60"
                                    : "hover:bg-surfaceMuted/50",
                                )}
                              >
                                {isSelected ? (
                                  <span className="absolute left-0 top-0 h-full w-0.5 bg-accent" />
                                ) : null}
                                <span className="min-w-0 flex-1">
                                  <span className="block truncate font-mono text-[12px] text-foreground">
                                    {item.value}
                                  </span>
                                  <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
                                    <span className="font-mono">{item.source}</span>
                                    <span aria-hidden>·</span>
                                    <span>{relativeTime(item.observed_at)}</span>
                                  </span>
                                </span>
                                <Badge tone={verificationTone(item.verification_status)} className="hidden shrink-0 sm:inline-flex">
                                  {humanizeKey(item.verification_status)}
                                </Badge>
                                <ConfidenceMeter value={item.confidence} className="shrink-0" />
                              </button>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : null}

          {tab === "entities" ? (
            <div className="divide-y divide-border">
              <div>
                <div className="flex items-center justify-between border-b border-border bg-surfaceMuted/50 px-3 py-1.5">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                    Extracted entities
                  </span>
                  <span className="tabular font-mono text-[10px] text-muted">{entities.length}</span>
                </div>
                {entities.length === 0 ? (
                  <p className="px-3.5 py-4 text-[12px] text-muted">
                    No entities were extracted from this investigation.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full border-collapse">
                      <thead>
                        <tr>
                          <th className="table-header">Type</th>
                          <th className="table-header">Value</th>
                          <th className="table-header">Evidence</th>
                        </tr>
                      </thead>
                      <tbody>
                        {entities.map((entity, index) => (
                          <tr key={`${entity.type}-${entity.normalized_value}-${index}`}>
                            <td className="table-cell whitespace-nowrap text-[12px] text-muted">
                              {humanizeKey(entity.type)}
                            </td>
                            <td className="table-cell max-w-[320px]">
                              <span className="block truncate font-mono text-[11.5px]">
                                {entity.value}
                              </span>
                            </td>
                            <td className="table-cell tabular font-mono text-[12px]">
                              {entity.evidence_count}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
              <div>
                <div className="flex items-center justify-between border-b border-border bg-surfaceMuted/50 px-3 py-1.5">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                    Relationships
                  </span>
                  <span className="tabular font-mono text-[10px] text-muted">{relationships.length}</span>
                </div>
                {relationships.length === 0 ? (
                  <p className="px-3.5 py-4 text-[12px] text-muted">
                    No relationships were built from the evidence.
                  </p>
                ) : (
                  <ul className="divide-y divide-border">
                    {relationships.map((rel, index) => (
                      <li
                        key={`${rel.predicate}-${rel.object_normalized}-${rel.source ?? ""}-${index}`}
                        className="px-3.5 py-2.5"
                      >
                        <div className="flex flex-wrap items-center gap-1.5 text-[12px]">
                          <span className="font-mono text-muted">{rel.subject_type}</span>
                          <span className="text-muted" aria-hidden>→</span>
                          <Badge tone="neutral" className="font-mono">
                            {rel.predicate}
                          </Badge>
                          <span className="text-muted" aria-hidden>→</span>
                          <span className="break-all font-mono text-foreground">{rel.object_value}</span>
                        </div>
                        <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-muted">
                          <Badge tone={verificationTone(rel.verification_status ?? "unverified")}>
                            {humanizeKey(rel.verification_status ?? "unverified")}
                          </Badge>
                          <span className="font-mono">{rel.source ?? "—"}</span>
                          <ConfidenceMeter value={rel.confidence} />
                          {rel.source_url ? (
                            <a
                              href={rel.source_url}
                              target="_blank"
                              rel="noreferrer noopener"
                              className="text-accent hover:underline"
                            >
                              source
                            </a>
                          ) : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          ) : null}

          {tab === "modules" ? (
            <div className="overflow-x-auto">
              {runs.length === 0 ? (
                <EmptyState
                  icon={<ListTree size={16} />}
                  title="No module runs"
                  description="Module runs will be recorded here as the orchestrator executes the plan."
                />
              ) : (
                <table className="w-full border-collapse">
                  <thead>
                    <tr>
                      <th className="table-header">Module</th>
                      <th className="table-header">Status</th>
                      <th className="table-header">Duration</th>
                      <th className="table-header">Summary</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runs.map((run) => (
                      <tr key={run.id}>
                        <td className="table-cell font-mono text-[12px]">{run.module}</td>
                        <td className="table-cell">
                          <StatusBadge status={run.status} />
                        </td>
                        <td className="table-cell tabular whitespace-nowrap font-mono text-[12px] text-muted">
                          {formatDuration(run.duration_ms)}
                        </td>
                        <td className="table-cell text-[12px] text-muted">
                          {run.summary || run.error_code || "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          ) : null}

          {tab === "events" ? (
            <div>
              {events.length === 0 ? (
                <EmptyState
                  icon={<ListTree size={16} />}
                  title="No execution events"
                  description="Events are recorded when the investigation is created and modules execute."
                />
              ) : (
                <ol className="divide-y divide-border">
                  {[...events].reverse().map((event) => (
                    <li key={event.id} className="flex items-start gap-3 px-3.5 py-2.5">
                      <span className="tabular mt-0.5 shrink-0 font-mono text-[11px] text-muted">
                        {formatTime(event.timestamp)}
                      </span>
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge tone="neutral" className="font-mono">
                            {event.type}
                          </Badge>
                          <span className="text-[12px] text-foreground">{event.message}</span>
                        </div>
                        {Object.keys(event.data ?? {}).length > 0 ? (
                          <pre className="scrollbar-thin mt-1 max-h-24 overflow-auto whitespace-pre-wrap break-words font-mono text-[10.5px] text-muted">
                            {JSON.stringify(event.data)}
                          </pre>
                        ) : null}
                      </div>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          ) : null}
        </Panel>

        <Panel className="min-w-0 self-start xl:sticky xl:top-[68px]">
          <PanelHeader title="Inspector" description="Selected finding details and provenance." />
          {!selected ? (
            <EmptyState
              icon={<Info size={16} />}
              title="No finding selected"
              description="Select a finding from the list to inspect its source, timestamp, verification state, and confidence rationale."
            />
          ) : (
            <div className="p-3.5">
              <div className="mb-3 flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                    {humanizeKey(selected.evidence_type)}
                  </div>
                  <div className="mt-1 break-all font-mono text-[12.5px] text-foreground">
                    {selected.value}
                  </div>
                </div>
                {selected.metadata?.demo ? (
                  <Badge tone="neutral" className="shrink-0 font-mono">
                    demo
                  </Badge>
                ) : null}
              </div>

              <div className="mb-3 rounded border border-border bg-surfaceMuted/40 px-2.5 py-2">
                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <span className="text-muted">Confidence</span>
                  <span className="tabular font-mono text-foreground">
                    {formatConfidence(selected.confidence)}
                  </span>
                </div>
                <ConfidenceMeter value={selected.confidence} showLabel={false} className="mt-1.5 [&>span:first-child]:w-full" />
                {selected.metadata?.confidence_rationale ? (
                  <p className="mt-2 text-[11.5px] leading-relaxed text-muted">
                    {selected.metadata.confidence_rationale}
                  </p>
                ) : null}
              </div>

              <dl className="divide-y divide-border border-y border-border">
                <KeyValue label="Source">
                  <span className="font-mono">{selected.source}</span>
                </KeyValue>
                <KeyValue label="Verification">
                  <Badge tone={verificationTone(selected.verification_status)}>
                    {humanizeKey(selected.verification_status)}
                  </Badge>
                </KeyValue>
                <KeyValue label="Observed">
                  <span title={selected.observed_at}>{formatDateTime(selected.observed_at)}</span>
                </KeyValue>
                <KeyValue label="Source URL">
                  {selected.source_url ? (
                    <a
                      href={selected.source_url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="break-all text-accent hover:underline"
                    >
                      {selected.source_url}
                    </a>
                  ) : (
                    <span className="text-muted">Not provided</span>
                  )}
                </KeyValue>
              </dl>

              {Array.isArray(selected.metadata?.sources) && selected.metadata.sources.length > 1 ? (
                <div className="mt-3">
                  <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
                    Source attribution
                  </h3>
                  <ul className="space-y-1.5">
                    {selected.metadata.sources.map((source, index) => (
                      <li
                        key={`${source.source}-${index}`}
                        className="rounded border border-border px-2 py-1.5 text-[11px]"
                      >
                        <div className="font-mono text-foreground">{source.source}</div>
                        <div className="mt-0.5 text-muted">{formatDateTime(source.observed_at)}</div>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div className="mt-3">
                <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
                  Metadata
                </h3>
                <pre className="scrollbar-thin max-h-48 overflow-auto rounded border border-border bg-surfaceMuted/40 p-2 font-mono text-[10.5px] leading-relaxed text-muted">
                  {JSON.stringify(selected.metadata, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </Panel>
      </div>
    </>
  );
}
