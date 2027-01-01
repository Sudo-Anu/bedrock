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
  Modal,
  Panel,
  PanelHeader,
  Select,
  Skeleton,
  StatusBadge,
  Tabs,
} from "@/components/ui";
import { InputTypeIcon } from "@/components/InputTypeIcon";
import { useGeneralPreferences } from "@/hooks/usePreferences";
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
  IdentityCandidate,
  IdentityPayload,
  Investigation,
  InvestigationEvent,
  ModuleRun,
  Report,
} from "@/types/api";

type DetailTab = "findings" | "identity" | "entities" | "modules" | "events";

function findingKey(item: EvidenceItem) {
  return `${item.evidence_type}|${item.source}|${item.value}`;
}

function verificationTone(status: string): "success" | "accent" | "warning" | "neutral" {
  if (
    status === "verified" ||
    status === "observed" ||
    status === "supported_candidate"
  ) {
    return "success";
  }
  if (status === "single_source" || status === "needs_review_candidate") return "accent";
  if (
    status === "reported" ||
    status === "inferred" ||
    status === "unverified" ||
    status === "quarantined_candidate"
  ) {
    return "warning";
  }
  return "neutral";
}

function attributionTone(band: string): "success" | "accent" | "warning" | "neutral" {
  if (band === "strong" || band === "very_strong") return "success";
  if (band === "supported") return "accent";
  if (band === "possible" || band === "weak") return "warning";
  return "neutral";
}

function existenceTone(state: string): "success" | "accent" | "warning" | "neutral" {
  if (state === "confirmed") return "success";
  if (state === "not_found" || state === "indeterminate") return "neutral";
  if (state === "restricted" || state === "rate_limited") return "warning";
  return "neutral";
}

function providerTone(status: string): "success" | "accent" | "warning" | "neutral" {
  if (status === "ok") return "success";
  if (status === "configured" || status === "no_results") return "accent";
  if (
    status === "rate_limited" ||
    status === "timeout" ||
    status === "unavailable" ||
    status === "restricted" ||
    status === "invalid_result"
  ) {
    return "warning";
  }
  return "neutral";
}

export function InvestigationDetailPage() {
  const { id = "" } = useParams();
  const [preferences] = useGeneralPreferences();
  const showDemoLabels = preferences.showDemoLabels;
  const [investigation, setInvestigation] = useState<Investigation | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [events, setEvents] = useState<InvestigationEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [pollError, setPollError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [tab, setTab] = useState<DetailTab>("findings");
  const [findingQuery, setFindingQuery] = useState("");
  const [verificationFilter, setVerificationFilter] = useState("all");
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [selectedCandidateId, setSelectedCandidateId] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [confirmCancelOpen, setConfirmCancelOpen] = useState(false);
  const timerRef = useRef<number | null>(null);
  const loadedIdRef = useRef<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    setPollError(null);
    setActionError(null);
    setInvestigation(null);
    setReport(null);
    setEvents([]);
    setSelectedKey(null);
    setSelectedCandidateId(null);
    setFindingQuery("");
    setVerificationFilter("all");
    setTab("findings");
    setConfirmCancelOpen(false);
  }, [id]);

  useEffect(() => {
    let active = true;
    if (timerRef.current) window.clearTimeout(timerRef.current);
    const isInitialLoad = loadedIdRef.current !== id;

    async function load(initial: boolean) {
      try {
        const [inv, eventsItems, rep] = await Promise.all([
          api.getInvestigation(id),
          api.getEvents(id),
          api.getResults(id),
        ]);
        if (!active) return;
        loadedIdRef.current = id;
        setInvestigation(inv);
        setEvents(eventsItems);
        setReport(rep);
        setError(null);
        setPollError(null);
        setLoading(false);
        if (isActiveStatus(inv.status)) {
          timerRef.current = window.setTimeout(() => void load(false), 650);
        }
      } catch (err) {
        if (!active) return;
        const message = err instanceof Error ? err.message : "Failed to load investigation.";
        if (initial) {
          setError(message);
          setLoading(false);
          return;
        }
        setPollError(message);
        timerRef.current = window.setTimeout(() => void load(false), 1500);
      }
    }

    if (id) void load(isInitialLoad);
    return () => {
      active = false;
      if (timerRef.current) window.clearTimeout(timerRef.current);
    };
  }, [id, reloadKey]);

  const findings = report?.findings ?? [];
  const entities = report?.entities ?? [];
  const relationships = report?.relationships ?? [];
  const runs: ModuleRun[] = investigation?.module_runs ?? report?.module_runs ?? [];
  const identity: IdentityPayload | null = report?.identity ?? null;
  const identityCandidates: IdentityCandidate[] =
    identity?.candidates ?? report?.candidates ?? [];
  const selectedCandidate = useMemo(
    () =>
      identityCandidates.find((item) => item.candidate_id === selectedCandidateId) ??
      identityCandidates[0] ??
      null,
    [identityCandidates, selectedCandidateId],
  );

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
    () => filteredFindings.find((item) => findingKey(item) === selectedKey) ?? null,
    [filteredFindings, selectedKey],
  );

  useEffect(() => {
    if (filteredFindings.length === 0) {
      setSelectedKey(null);
      return;
    }
    if (!selectedKey || !filteredFindings.some((item) => findingKey(item) === selectedKey)) {
      setSelectedKey(findingKey(filteredFindings[0]));
    }
  }, [filteredFindings, selectedKey]);

  useEffect(() => {
    if (identityCandidates.length === 0) {
      setSelectedCandidateId(null);
      return;
    }
    if (
      !selectedCandidateId ||
      !identityCandidates.some((item) => item.candidate_id === selectedCandidateId)
    ) {
      setSelectedCandidateId(identityCandidates[0].candidate_id);
    }
  }, [identityCandidates, selectedCandidateId]);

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

  function requestCancel() {
    if (!investigation || cancelling) return;
    if (preferences.confirmDestructive) setConfirmCancelOpen(true);
    else void handleCancel();
  }

  function handleConfirmCancel() {
    setConfirmCancelOpen(false);
    void handleCancel();
  }

  async function handleRefresh() {
    if (!investigation) return;
    setRefreshing(true);
    setActionError(null);
    try {
      await api.refreshInvestigation(investigation.id, []);
      setReport(null);
      setPollError(null);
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
            <div className="flex flex-wrap items-center justify-center gap-3">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setLoading(true);
                  setError(null);
                  setReloadKey((key) => key + 1);
                }}
              >
                Retry
              </Button>
              <Link
                to="/investigations"
                className="text-[13px] font-medium text-accent hover:underline"
              >
                Back to investigations
              </Link>
            </div>
          }
        />
      </Panel>
    );
  }

  const detailTabs = [
    { value: "findings", label: "Findings", count: findings.length },
    ...(identity
      ? [{ value: "identity", label: "Identity", count: identityCandidates.length }]
      : []),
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

      {pollError ? (
        <ErrorBanner
          message={`Live updates interrupted: ${pollError}`}
          onRetry={() => setReloadKey((key) => key + 1)}
          className="mb-4"
        />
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
                <ConfidenceMeter value={report?.summary?.overall_confidence} />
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
                  onClick={requestCancel}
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

          {tab === "identity" && identity ? (
            <div className="divide-y divide-border">
              <div className="space-y-2 p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="warning">Candidate associations — not proof of identity</Badge>
                  {identity.partial ? <Badge tone="warning">Partial results</Badge> : null}
                  <Badge tone="neutral" className="font-mono">
                    {identity.search_mode}
                  </Badge>
                  <Badge tone={identity.ambiguity === "high" ? "warning" : "neutral"}>
                    {identity.ambiguity} ambiguity
                  </Badge>
                </div>
                {identity.warnings.length > 0 ? (
                  <ul className="space-y-1 rounded border border-warning/25 bg-warning-soft px-2.5 py-2 text-[11.5px] text-warning">
                    {identity.warnings.map((warning, index) => (
                      <li key={`${warning}-${index}`}>• {warning}</li>
                    ))}
                  </ul>
                ) : null}
                <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
                  {[
                    ["Seeds", identity.counts.seeds ?? 0],
                    ["Queries", identity.counts.queries ?? 0],
                    ["Search hits", identity.counts.search_hits ?? 0],
                    ["Candidates", identity.counts.candidates ?? 0],
                    ["Quarantined", identity.counts.quarantined_candidates ?? 0],
                    ["Provider failures", identity.counts.provider_failures ?? 0],
                  ].map(([label, value]) => (
                    <div key={label} className="rounded border border-border px-2 py-1.5">
                      <div className="text-[10px] font-medium uppercase tracking-wide text-muted">
                        {label}
                      </div>
                      <div className="tabular mt-0.5 font-mono text-[13px] text-foreground">
                        {value}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between border-b border-border bg-surfaceMuted/50 px-3 py-1.5">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                    Candidates
                  </span>
                  <span className="tabular font-mono text-[10px] text-muted">
                    {identityCandidates.length}
                  </span>
                </div>
                {identityCandidates.length === 0 ? (
                  <p className="px-3.5 py-4 text-[12px] text-muted">
                    No candidate profiles were discovered. Review provider statuses below for
                    partial or unavailable sources.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full border-collapse">
                      <thead>
                        <tr>
                          <th className="table-header">Candidate</th>
                          <th className="table-header">Existence</th>
                          <th className="table-header">Attribution</th>
                          <th className="table-header">Uniqueness</th>
                          <th className="table-header">Families</th>
                          <th className="table-header">State</th>
                        </tr>
                      </thead>
                      <tbody>
                        {identityCandidates.map((candidate) => {
                          const active = candidate.candidate_id === selectedCandidate?.candidate_id;
                          return (
                            <tr
                              key={candidate.candidate_id}
                              onClick={() => setSelectedCandidateId(candidate.candidate_id)}
                              className={cn(
                                "cursor-pointer border-t border-border transition-colors",
                                active ? "bg-accent-soft/60" : "hover:bg-surfaceMuted/40",
                                candidate.quarantined && !active ? "opacity-75" : "",
                              )}
                            >
                              <td className="table-cell max-w-[240px]">
                                <div className="truncate font-mono text-[12px] text-foreground">
                                  {candidate.candidate_value}
                                </div>
                                <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
                                  <span>{candidate.platform ?? "unknown platform"}</span>
                                  {candidate.pivot_depth > 0 ? (
                                    <Badge tone="neutral">pivot depth {candidate.pivot_depth}</Badge>
                                  ) : null}
                                </div>
                                {candidate.profile_url ? (
                                  <a
                                    href={candidate.profile_url}
                                    target="_blank"
                                    rel="noreferrer noopener"
                                    onClick={(event) => event.stopPropagation()}
                                    className="mt-0.5 block max-w-full truncate text-[11px] text-accent hover:underline"
                                  >
                                    {candidate.profile_url}
                                  </a>
                                ) : null}
                              </td>
                              <td className="table-cell whitespace-nowrap">
                                <Badge tone={existenceTone(candidate.existence_state)}>
                                  {humanizeKey(candidate.existence_state)}
                                </Badge>
                                <div className="mt-1 text-[11px] text-muted">
                                  {formatConfidence(candidate.existence_confidence)}
                                </div>
                              </td>
                              <td className="table-cell min-w-[130px]">
                                <div className="flex items-center gap-1.5">
                                  <ConfidenceMeter value={candidate.attribution_score} />
                                  <Badge tone={attributionTone(candidate.attribution_band)}>
                                    {humanizeKey(candidate.attribution_band)}
                                  </Badge>
                                </div>
                                <div className="mt-0.5 text-[11px] text-muted">
                                  {candidate.supporting_signal_families.length} supporting signal
                                  {candidate.supporting_signal_families.length === 1 ? "" : "s"}
                                </div>
                              </td>
                              <td className="table-cell whitespace-nowrap text-[11px] text-muted">
                                {candidate.uniqueness ? (
                                  <>
                                    <Badge tone="neutral">
                                      {humanizeKey(candidate.uniqueness.band)}
                                    </Badge>
                                    <div className="mt-0.5 tabular font-mono">
                                      {formatConfidence(candidate.uniqueness.score)}
                                    </div>
                                  </>
                                ) : (
                                  "—"
                                )}
                              </td>
                              <td className="table-cell tabular font-mono text-[12px]">
                                {candidate.independent_source_families.length}
                              </td>
                              <td className="table-cell">
                                {candidate.quarantined ? (
                                  <Badge tone="warning">Quarantined</Badge>
                                ) : candidate.requires_review ? (
                                  <Badge tone="accent">Needs review</Badge>
                                ) : (
                                  <Badge tone="success">Supported candidate</Badge>
                                )}
                                {candidate.conflict_reasons.length > 0 ? (
                                  <div className="mt-1 text-[11px] text-warning">
                                    {candidate.conflict_reasons.length} conflict
                                    {candidate.conflict_reasons.length === 1 ? "" : "s"}
                                  </div>
                                ) : null}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div>
                <div className="flex items-center justify-between border-b border-border bg-surfaceMuted/50 px-3 py-1.5">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                    Provider status
                  </span>
                  <span className="tabular font-mono text-[10px] text-muted">
                    {identity.provider_statuses.length}
                  </span>
                </div>
                {identity.provider_statuses.length === 0 ? (
                  <p className="px-3.5 py-3 text-[12px] text-muted">
                    No provider calls were required for this investigation.
                  </p>
                ) : (
                  <ul className="divide-y divide-border">
                    {identity.provider_statuses.map((provider) => (
                      <li
                        key={`${provider.kind}-${provider.name}`}
                        className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2 text-[12px]"
                      >
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-mono text-foreground">{provider.name}</span>
                            <Badge tone="neutral">{humanizeKey(provider.kind)}</Badge>
                            <Badge tone={providerTone(provider.status)}>
                              {humanizeKey(provider.status)}
                            </Badge>
                          </div>
                          {provider.message ? (
                            <div className="mt-0.5 text-[11px] text-muted">{provider.message}</div>
                          ) : null}
                        </div>
                        <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted">
                          <span className="tabular font-mono">
                            {provider.successes}/{provider.calls} ok
                          </span>
                          {provider.failures > 0 ? (
                            <span className="tabular font-mono text-warning">
                              {provider.failures} failed
                            </span>
                          ) : null}
                          {provider.retries > 0 ? (
                            <span className="tabular font-mono">{provider.retries} retries</span>
                          ) : null}
                          {provider.cache_hits > 0 || provider.cache_hit ? (
                            <span className="font-mono">cache hit</span>
                          ) : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {identity.pivots.length > 0 ? (
                <div>
                  <div className="flex items-center justify-between border-b border-border bg-surfaceMuted/50 px-3 py-1.5">
                    <span className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                      Bounded pivots
                    </span>
                    <span className="tabular font-mono text-[10px] text-muted">
                      {identity.pivots.length}
                    </span>
                  </div>
                  <ul className="divide-y divide-border">
                    {identity.pivots.map((pivot) => (
                      <li key={pivot.pivot_id} className="px-3.5 py-2 text-[12px]">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-foreground">{pivot.value}</span>
                          <Badge tone="neutral">depth {pivot.depth}</Badge>
                          <Badge tone={pivot.status === "processed" ? "success" : "neutral"}>
                            {humanizeKey(pivot.status)}
                          </Badge>
                          <Badge tone="neutral">{humanizeKey(pivot.pivot_type)}</Badge>
                        </div>
                        <div className="mt-0.5 text-[11px] text-muted">
                          from {pivot.source_candidate_id}
                          {pivot.rejection_reason ? ` · ${pivot.rejection_reason}` : ""}
                          {pivot.source_url ? ` · ${pivot.source_url}` : ""}
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div>
                <div className="flex items-center justify-between border-b border-border bg-surfaceMuted/50 px-3 py-1.5">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                    Query provenance
                  </span>
                  <span className="tabular font-mono text-[10px] text-muted">
                    {identity.queries.length}
                  </span>
                </div>
                {identity.queries.length === 0 ? (
                  <p className="px-3.5 py-3 text-[12px] text-muted">No search queries were planned.</p>
                ) : (
                  <div className="scrollbar-thin max-h-64 overflow-auto">
                    <ul className="divide-y divide-border">
                      {identity.queries.map((query) => (
                        <li key={query.query_id} className="px-3.5 py-2 text-[11.5px]">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge tone="neutral" className="font-mono">
                              {query.template_id}
                            </Badge>
                            <Badge tone="neutral">{humanizeKey(query.query_stage)}</Badge>
                            <Badge tone={query.status === "executed" ? "success" : "neutral"}>
                              {humanizeKey(query.status)}
                            </Badge>
                            <span className="tabular font-mono text-[10px] text-muted">
                              {query.result_count} result{query.result_count === 1 ? "" : "s"}
                            </span>
                          </div>
                          <div className="mt-1 break-words font-mono text-[11px] text-foreground">
                            {query.query_text}
                          </div>
                          {query.provider_results.length > 0 ? (
                            <div className="mt-1 flex flex-wrap gap-1">
                              {query.provider_results.map((result, index) => (
                                <Badge key={index} tone="accent" className="font-mono">
                                  {String(result.provider ?? "provider")} ·{" "}
                                  {String(result.status ?? "ok")}
                                </Badge>
                              ))}
                            </div>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>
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
                        {rel.metadata?.certainty_label ? (
                          <p className="mt-1 text-[11px] text-muted">
                            {rel.metadata.certainty_label}
                            {Array.isArray(rel.metadata.conflict_reasons) &&
                            rel.metadata.conflict_reasons.length > 0
                              ? ` · Conflicts: ${rel.metadata.conflict_reasons.join("; ")}`
                              : ""}
                          </p>
                        ) : null}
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
          <PanelHeader
            title="Inspector"
            description={
              tab === "identity"
                ? "Selected candidate details, scores, and provenance."
                : "Selected finding details and provenance."
            }
          />
          {tab === "identity" && identity ? (
            selectedCandidate ? (
              <div className="scrollbar-thin max-h-[calc(100vh-170px)] overflow-auto p-3.5">
                <div className="mb-3 flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                      {selectedCandidate.platform
                        ? humanizeKey(selectedCandidate.platform)
                        : "Identity candidate"}
                    </div>
                    <div className="mt-1 break-all font-mono text-[12.5px] text-foreground">
                      {selectedCandidate.candidate_value}
                    </div>
                    {selectedCandidate.profile_url ? (
                      <a
                        href={selectedCandidate.profile_url}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="mt-1 block break-all text-[11px] text-accent hover:underline"
                      >
                        {selectedCandidate.profile_url}
                      </a>
                    ) : null}
                  </div>
                  {selectedCandidate.quarantined ? (
                    <Badge tone="warning" className="shrink-0">
                      Quarantined
                    </Badge>
                  ) : selectedCandidate.requires_review ? (
                    <Badge tone="accent" className="shrink-0">
                      Needs review
                    </Badge>
                  ) : (
                    <Badge tone="success" className="shrink-0">
                      Supported
                    </Badge>
                  )}
                </div>

                <div className="mb-3 rounded border border-warning/25 bg-warning-soft px-2.5 py-2 text-[11.5px] leading-relaxed text-warning">
                  {selectedCandidate.warning ??
                    "Candidate association is evidence-backed, not proof of identity."}
                </div>

                <div className="mb-3 rounded border border-border bg-surfaceMuted/40 px-2.5 py-2">
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="text-muted">Attribution score</span>
                    <span className="tabular font-mono text-foreground">
                      {formatConfidence(selectedCandidate.attribution_score)}
                    </span>
                  </div>
                  <ConfidenceMeter
                    value={selectedCandidate.attribution_score}
                    showLabel={false}
                    className="mt-1.5 [&>span:first-child]:w-full"
                  />
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    <Badge tone={attributionTone(selectedCandidate.attribution_band)}>
                      {humanizeKey(selectedCandidate.attribution_band)}
                    </Badge>
                    <Badge tone="neutral" className="font-mono">
                      {selectedCandidate.model_version}
                    </Badge>
                  </div>
                  {selectedCandidate.conflict_reasons.length > 0 ? (
                    <ul className="mt-2 space-y-1 text-[11.5px] text-warning">
                      {selectedCandidate.conflict_reasons.map((reason, index) => (
                        <li key={`${reason}-${index}`}>• {reason}</li>
                      ))}
                    </ul>
                  ) : null}
                </div>

                <dl className="divide-y divide-border border-y border-border">
                  <KeyValue label="Existence">
                    <Badge tone={existenceTone(selectedCandidate.existence_state)}>
                      {humanizeKey(selectedCandidate.existence_state)}
                    </Badge>
                    <span className="ml-1.5 tabular font-mono text-[11px] text-muted">
                      {formatConfidence(selectedCandidate.existence_confidence)}
                    </span>
                  </KeyValue>
                  <KeyValue label="Identifier type">
                    {humanizeKey(selectedCandidate.identifier_type)}
                  </KeyValue>
                  <KeyValue label="Generated by">
                    <span className="font-mono">{selectedCandidate.generated_by}</span>
                  </KeyValue>
                  <KeyValue label="Transformation">
                    <span className="break-all font-mono text-[11px]">
                      {selectedCandidate.transformation_rule ?? "Seed value"}
                    </span>
                  </KeyValue>
                  <KeyValue label="Seed">
                    <span className="font-mono text-[11px]">{selectedCandidate.seed_id}</span>
                  </KeyValue>
                  <KeyValue label="Pivot depth">
                    <span className="tabular font-mono">{selectedCandidate.pivot_depth}</span>
                    {selectedCandidate.parent_candidate_id ? (
                      <span className="ml-1.5 break-all font-mono text-[10.5px] text-muted">
                        parent {selectedCandidate.parent_candidate_id}
                      </span>
                    ) : null}
                  </KeyValue>
                  <KeyValue label="Source URL">
                    {selectedCandidate.source_url ? (
                      <a
                        href={selectedCandidate.source_url}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="break-all text-accent hover:underline"
                      >
                        {selectedCandidate.source_url}
                      </a>
                    ) : (
                      <span className="text-muted">Not provided</span>
                    )}
                  </KeyValue>
                  <KeyValue label="Independent families">
                    <span className="tabular font-mono">
                      {selectedCandidate.independent_source_families.length}
                    </span>
                    <span className="ml-1.5 text-[11px] text-muted">
                      {selectedCandidate.independent_source_families.join(", ") || "none yet"}
                    </span>
                  </KeyValue>
                </dl>

                {selectedCandidate.uniqueness ? (
                  <div className="mt-3">
                    <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
                      Uniqueness ({humanizeKey(selectedCandidate.uniqueness.band)})
                    </h3>
                    <div className="space-y-1 rounded border border-border px-2.5 py-2 text-[11px]">
                      {[
                        ["Score", selectedCandidate.uniqueness.score],
                        ["Length", selectedCandidate.uniqueness.length_signal],
                        ["Character pattern", selectedCandidate.uniqueness.character_pattern_signal],
                        ["Collision", selectedCandidate.uniqueness.collision_signal],
                      ].map(([label, value]) => (
                        <div key={String(label)} className="flex items-center justify-between gap-2">
                          <span className="text-muted">{label}</span>
                          <span className="tabular font-mono text-foreground">
                            {formatConfidence(Number(value))}
                          </span>
                        </div>
                      ))}
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-muted">Collision count</span>
                        <span className="tabular font-mono text-foreground">
                          {selectedCandidate.uniqueness.collision_count}
                        </span>
                      </div>
                    </div>
                  </div>
                ) : null}

                {selectedCandidate.supporting_signal_families.length > 0 ? (
                  <div className="mt-3">
                    <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
                      Supporting signals
                    </h3>
                    <div className="flex flex-wrap gap-1">
                      {selectedCandidate.supporting_signal_families.map((family) => (
                        <Badge key={family} tone="success" className="font-mono">
                          {family}
                        </Badge>
                      ))}
                    </div>
                  </div>
                ) : null}

                <div className="mt-3">
                  <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
                    Score contributions
                  </h3>
                  {selectedCandidate.scoring_factors.length === 0 ? (
                    <p className="text-[11.5px] text-muted">No scoring factors recorded.</p>
                  ) : (
                    <ul className="space-y-1.5">
                      {selectedCandidate.scoring_factors.map((factor, index) => (
                        <li
                          key={`${factor.signal}-${index}`}
                          className="rounded border border-border px-2 py-1.5 text-[11px]"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono text-foreground">{factor.signal}</span>
                            <span
                              className={cn(
                                "tabular font-mono",
                                factor.contribution < 0 ? "text-warning" : "text-success",
                              )}
                            >
                              {factor.contribution >= 0 ? "+" : ""}
                              {factor.contribution.toFixed(3)}
                            </span>
                          </div>
                          {factor.note ? (
                            <p className="mt-0.5 text-[10.5px] text-muted">{factor.note}</p>
                          ) : null}
                          <div className="mt-0.5 text-[10px] text-muted">
                            weight {factor.weight} · multiplier {factor.multiplier}
                            {factor.source_family ? ` · ${factor.source_family}` : ""}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {selectedCandidate.discovered_by_queries.length > 0 ? (
                  <div className="mt-3">
                    <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
                      Discovered by queries
                    </h3>
                    <ul className="space-y-1.5">
                      {identity.queries
                        .filter((query) =>
                          selectedCandidate.discovered_by_queries.includes(query.query_id),
                        )
                        .map((query) => (
                          <li
                            key={query.query_id}
                            className="rounded border border-border px-2 py-1.5 text-[10.5px]"
                          >
                            <div className="flex flex-wrap items-center gap-1">
                              <Badge tone="neutral" className="font-mono">
                                {query.template_id}
                              </Badge>
                              <Badge tone="neutral">{humanizeKey(query.query_stage)}</Badge>
                              {query.provider_results.map((result, index) => (
                                <Badge key={index} tone="accent" className="font-mono">
                                  {String(result.provider ?? "provider")}
                                </Badge>
                              ))}
                            </div>
                            <div className="mt-1 break-words font-mono text-foreground">
                              {query.query_text}
                            </div>
                          </li>
                        ))}
                    </ul>
                  </div>
                ) : null}

                <div className="mt-3">
                  <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
                    Verified public fields
                  </h3>
                  <pre className="scrollbar-thin max-h-40 overflow-auto rounded border border-border bg-surfaceMuted/40 p-2 font-mono text-[10.5px] leading-relaxed text-muted">
                    {JSON.stringify(
                      {
                        ...selectedCandidate.profile_fields,
                        links: selectedCandidate.links,
                      },
                      null,
                      2,
                    )}
                  </pre>
                </div>

                <div className="mt-3">
                  <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
                    Evidence references
                  </h3>
                  <div className="space-y-1 rounded border border-border px-2.5 py-2 text-[10.5px]">
                    <div>
                      <span className="text-muted">Supporting: </span>
                      <span className="break-all font-mono text-foreground">
                        {selectedCandidate.positive_evidence_ids.join(", ") || "none"}
                      </span>
                    </div>
                    <div>
                      <span className="text-muted">Contradicting: </span>
                      <span className="break-all font-mono text-foreground">
                        {selectedCandidate.negative_evidence_ids.join(", ") || "none"}
                      </span>
                    </div>
                    <div>
                      <span className="text-muted">Existence: </span>
                      <span className="break-all font-mono text-foreground">
                        {selectedCandidate.existence_evidence_ids.join(", ") || "none"}
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <EmptyState
                icon={<Info size={16} />}
                title="No candidate selected"
                description="Select an identity candidate to inspect its score breakdown and provenance."
              />
            )
          ) : !selected ? (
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
                {selected.metadata?.demo && showDemoLabels ? (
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

      <Modal
        open={confirmCancelOpen}
        onClose={() => {
          if (!cancelling) setConfirmCancelOpen(false);
        }}
        title="Cancel investigation?"
        description={investigation.value}
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => setConfirmCancelOpen(false)}
              disabled={cancelling}
            >
              Keep running
            </Button>
            <Button variant="danger" onClick={handleConfirmCancel} disabled={cancelling}>
              <Ban size={13} aria-hidden />
              {cancelling ? "Cancelling…" : "Cancel run"}
            </Button>
          </>
        }
      >
        <p className="text-[12.5px] leading-relaxed text-muted">
          Cancelling stops the run before completion. Any evidence not yet aggregated will not be
          stored, and the investigation will be marked as cancelled.
        </p>
      </Modal>
    </>
  );
}
