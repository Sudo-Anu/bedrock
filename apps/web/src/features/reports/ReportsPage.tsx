import { Download, Eye, FileText, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  Button,
  ConfidenceMeter,
  EmptyState,
  ErrorBanner,
  Modal,
  PageHeader,
  Panel,
  Skeleton,
  StatusBadge,
} from "@/components/ui";
import { InputTypeIcon } from "@/components/InputTypeIcon";
import { useGeneralPreferences } from "@/hooks/usePreferences";
import { api } from "@/lib/api";
import {
  downloadJson,
  formatConfidence,
  formatDateTime,
  formatDuration,
  humanizeKey,
  inputTypeLabel,
} from "@/lib/utils";
import type { Investigation, Report } from "@/types/api";

export function ReportsPage() {
  const [preferences] = useGeneralPreferences();
  const showDemoLabels = preferences.showDemoLabels;
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [exportingId, setExportingId] = useState<string | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ investigation: Investigation; report: Report } | null>(
    null,
  );
  const previewSequence = useRef(0);

  async function load() {
    setError(null);
    setLoading(true);
    try {
      setInvestigations(await api.listInvestigations());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reports.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return investigations;
    return investigations.filter(
      (item) =>
        item.value.toLowerCase().includes(needle) ||
        item.input_type.includes(needle) ||
        item.status.includes(needle),
    );
  }, [investigations, query]);

  async function exportReport(investigation: Investigation) {
    setExportingId(investigation.id);
    setError(null);
    try {
      const report = await api.getResults(investigation.id);
      downloadJson(`investigation-${investigation.id.slice(0, 8)}.json`, report);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    } finally {
      setExportingId(null);
    }
  }

  async function openPreview(investigation: Investigation) {
    const sequence = ++previewSequence.current;
    setPreviewOpen(true);
    setPreview(null);
    setPreviewError(null);
    setPreviewLoading(true);
    try {
      const report = await api.getResults(investigation.id);
      if (sequence !== previewSequence.current) return;
      setPreview({ investigation, report });
    } catch (err) {
      if (sequence !== previewSequence.current) return;
      setPreviewError(err instanceof Error ? err.message : "Could not load report preview.");
    } finally {
      if (sequence === previewSequence.current) setPreviewLoading(false);
    }
  }

  function closePreview() {
    previewSequence.current += 1;
    setPreviewOpen(false);
    setPreview(null);
    setPreviewError(null);
    setPreviewLoading(false);
  }

  return (
    <>
      <PageHeader
        title="Reports"
        description="Export structured investigation reports with evidence provenance, module outcomes, and confidence rationale."
      />

      {error ? <ErrorBanner message={error} onRetry={() => void load()} className="mb-4" /> : null}

      <Panel>
        <div className="flex flex-wrap items-center gap-2 border-b border-border p-3">
          <div className="relative min-w-[180px] flex-1">
            <Search
              size={14}
              className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted"
              aria-hidden
            />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Filter reports by input, type, or status…"
              aria-label="Filter reports"
              className="h-8 w-full rounded border border-border bg-surface pl-8 pr-2.5 text-[13px] placeholder:text-muted/80 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
            />
          </div>
          <span className="text-[12px] text-muted">
            JSON export · report version 1.0
          </span>
        </div>

        {loading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 5 }).map((_, index) => (
              <Skeleton key={index} className="h-9 w-full" />
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={<FileText size={16} />}
            title={investigations.length === 0 ? "No reports available" : "No matching reports"}
            description={
              investigations.length === 0
                ? "Reports are generated from investigation results. Run an investigation first."
                : "Adjust the filter to find a report."
            }
            action={
              investigations.length === 0 ? (
                <Link
                  to="/investigations/new"
                  className="text-[13px] font-medium text-accent hover:underline"
                >
                  New investigation
                </Link>
              ) : undefined
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="table-header">Investigation</th>
                  <th className="table-header">Status</th>
                  <th className="table-header">Findings</th>
                  <th className="table-header">Confidence</th>
                  <th className="table-header">Completed</th>
                  <th className="table-header text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((item) => (
                  <tr key={item.id} className="hover:bg-surfaceMuted/40">
                    <td className="table-cell max-w-[320px]">
                      <div className="flex items-center gap-2">
                        <InputTypeIcon type={item.input_type} className="shrink-0 text-muted" />
                        <span className="truncate font-mono text-[12px]">{item.value}</span>
                      </div>
                      <div className="mt-0.5 pl-[22px] text-[11px] text-muted">
                        {inputTypeLabel(item.input_type)} · {item.mode} mode
                      </div>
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
                    <td className="table-cell whitespace-nowrap text-[12px] text-muted">
                      {formatDateTime(item.completed_at)}
                    </td>
                    <td className="table-cell">
                      <div className="flex items-center justify-end gap-1.5">
                        <Link
                          to={`/investigations/${item.id}`}
                          className="rounded px-2 py-1 text-[12px] font-medium text-muted hover:bg-surfaceMuted hover:text-foreground"
                        >
                          Open
                        </Link>
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => void openPreview(item)}
                        >
                          <Eye size={13} aria-hidden />
                          Preview
                        </Button>
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={exportingId === item.id}
                          onClick={() => void exportReport(item)}
                        >
                          <Download size={13} aria-hidden />
                          {exportingId === item.id ? "Exporting…" : "JSON"}
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Modal
        open={previewOpen}
        onClose={closePreview}
        title="Report preview"
        description={
          preview
            ? `${preview.investigation.value} · ${inputTypeLabel(preview.investigation.input_type)}`
            : previewError
              ? "Preview unavailable"
              : "Loading report…"
        }
        wide
        footer={
          <>
            <Button variant="secondary" onClick={closePreview}>
              Close
            </Button>
            {preview ? (
              <Button
                variant="primary"
                disabled={exportingId === preview.investigation.id}
                onClick={() => void exportReport(preview.investigation)}
              >
                <Download size={14} aria-hidden />
                {exportingId === preview.investigation.id ? "Exporting…" : "Export JSON"}
              </Button>
            ) : null}
          </>
        }
      >
        {previewLoading ? (
          <div className="space-y-2">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : previewError ? (
          <ErrorBanner message={previewError} />
        ) : preview ? (
          <div className="space-y-5">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <PreviewMetric label="Status" value={<StatusBadge status={preview.investigation.status} kind="investigation" />} />
              <PreviewMetric
                label="Findings"
                value={<span className="tabular font-mono">{preview.report.findings.length}</span>}
              />
              <PreviewMetric
                label="Entities"
                value={<span className="tabular font-mono">{preview.report.entities?.length ?? 0}</span>}
              />
              <PreviewMetric
                label="Relationships"
                value={<span className="tabular font-mono">{preview.report.relationships?.length ?? 0}</span>}
              />
              <PreviewMetric
                label="Overall confidence"
                value={<ConfidenceMeter value={preview.report.summary.overall_confidence} />}
              />
            </div>

            <div>
              <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted">
                Module outcomes
              </h3>
              <div className="overflow-x-auto rounded border border-border">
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
                    {preview.report.modules.map((module) => (
                      <tr key={module.module}>
                        <td className="table-cell font-mono text-[12px]">{module.module}</td>
                        <td className="table-cell">
                          <StatusBadge status={module.status} />
                        </td>
                        <td className="table-cell tabular font-mono text-[12px] text-muted">
                          {formatDuration(module.duration_ms)}
                        </td>
                        <td className="table-cell text-[12px] text-muted">
                          {module.summary || "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {preview.report.identity ? (
              <div className="space-y-4">
                <div>
                  <div className="mb-2 flex flex-wrap items-center gap-2">
                    <h3 className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                      Identity candidates ({preview.report.identity.candidates.length})
                    </h3>
                    <Badge tone="warning">Candidate associations — not proof of identity</Badge>
                    {preview.report.identity.partial ? (
                      <Badge tone="warning">Partial results</Badge>
                    ) : null}
                    {preview.report.identity.warnings.length > 0 ? (
                      <Badge tone="neutral">
                        {preview.report.identity.warnings.length} warning
                        {preview.report.identity.warnings.length === 1 ? "" : "s"}
                      </Badge>
                    ) : null}
                  </div>
                  {preview.report.identity.candidates.length === 0 ? (
                    <p className="rounded border border-border px-3 py-3 text-[12px] text-muted">
                      No identity candidates were returned.
                    </p>
                  ) : (
                    <div className="overflow-x-auto rounded border border-border">
                      <table className="w-full border-collapse">
                        <thead>
                          <tr>
                            <th className="table-header">Candidate</th>
                            <th className="table-header">Platform</th>
                            <th className="table-header">Existence</th>
                            <th className="table-header">Attribution</th>
                            <th className="table-header">Uniqueness</th>
                            <th className="table-header">State</th>
                          </tr>
                        </thead>
                        <tbody>
                          {preview.report.identity.candidates.map((candidate) => (
                            <tr key={candidate.candidate_id}>
                              <td className="table-cell max-w-[180px]">
                                <span className="block truncate font-mono text-[11.5px]">
                                  {candidate.candidate_value}
                                </span>
                                {candidate.profile_url ? (
                                  <span className="block max-w-full truncate text-[10.5px] text-muted">
                                    {candidate.profile_url}
                                  </span>
                                ) : null}
                              </td>
                              <td className="table-cell text-[11.5px] text-muted">
                                {candidate.platform ?? "—"}
                              </td>
                              <td className="table-cell text-[11.5px]">
                                {humanizeKey(candidate.existence_state)}
                              </td>
                              <td className="table-cell">
                                <div className="flex items-center gap-1.5">
                                  <ConfidenceMeter value={candidate.attribution_score} />
                                  <Badge tone="neutral">{humanizeKey(candidate.attribution_band)}</Badge>
                                </div>
                              </td>
                              <td className="table-cell text-[11.5px] text-muted">
                                {candidate.uniqueness
                                  ? `${humanizeKey(candidate.uniqueness.band)} · ${formatConfidence(
                                      candidate.uniqueness.score,
                                    )}`
                                  : "—"}
                              </td>
                              <td className="table-cell text-[11.5px]">
                                {candidate.quarantined
                                  ? "Quarantined"
                                  : candidate.requires_review
                                    ? "Needs review"
                                    : "Supported candidate"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                  <div>
                    <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted">
                      Provider status ({preview.report.identity.provider_statuses.length})
                    </h3>
                    <div className="overflow-x-auto rounded border border-border">
                      <table className="w-full border-collapse">
                        <thead>
                          <tr>
                            <th className="table-header">Provider</th>
                            <th className="table-header">Status</th>
                            <th className="table-header">Calls</th>
                          </tr>
                        </thead>
                        <tbody>
                          {preview.report.identity.provider_statuses.map((provider) => (
                            <tr key={`${provider.kind}-${provider.name}`}>
                              <td className="table-cell font-mono text-[11.5px]">
                                {provider.name}
                                <span className="ml-1 text-[10px] text-muted">
                                  {humanizeKey(provider.kind)}
                                </span>
                              </td>
                              <td className="table-cell text-[11.5px]">
                                {humanizeKey(provider.status)}
                              </td>
                              <td className="table-cell tabular font-mono text-[11.5px] text-muted">
                                {provider.successes}/{provider.calls}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                  <div>
                    <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted">
                      Query provenance ({preview.report.identity.queries.length})
                    </h3>
                    <div className="scrollbar-thin max-h-52 overflow-auto rounded border border-border">
                      <ul className="divide-y divide-border">
                        {preview.report.identity.queries.map((query) => (
                          <li key={query.query_id} className="px-2.5 py-2 text-[11px]">
                            <div className="flex flex-wrap items-center gap-1">
                              <Badge tone="neutral" className="font-mono">
                                {query.template_id}
                              </Badge>
                              <Badge tone="neutral">{humanizeKey(query.query_stage)}</Badge>
                              {query.provider_results.map((result, index) => (
                                <Badge key={index} tone="accent" className="font-mono">
                                  {String(result.provider ?? "provider")} ·{" "}
                                  {String(result.status ?? "ok")}
                                </Badge>
                              ))}
                            </div>
                            <div className="mt-1 break-words font-mono text-[10.5px] text-foreground">
                              {query.query_text}
                            </div>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              </div>
            ) : null}

            <div>
              <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted">
                Findings ({preview.report.findings.length})
              </h3>
              {preview.report.findings.length === 0 ? (
                <p className="rounded border border-border px-3 py-4 text-[12px] text-muted">
                  No findings were recorded for this investigation.
                </p>
              ) : (
                <div className="overflow-x-auto rounded border border-border">
                  <table className="w-full border-collapse">
                    <thead>
                      <tr>
                        <th className="table-header">Type</th>
                        <th className="table-header">Value</th>
                        <th className="table-header">Source</th>
                        <th className="table-header">Verification</th>
                        <th className="table-header">Confidence</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.report.findings.map((finding, index) => (
                        <tr key={`${finding.evidence_type}-${finding.value}-${index}`}>
                          <td className="table-cell whitespace-nowrap text-[12px] text-muted">
                            {humanizeKey(finding.evidence_type)}
                            {finding.metadata?.demo && showDemoLabels ? (
                              <Badge tone="neutral" className="ml-1.5 font-mono">
                                demo
                              </Badge>
                            ) : null}
                          </td>
                          <td className="table-cell max-w-[220px]">
                            <span className="block truncate font-mono text-[11.5px]">
                              {finding.value}
                            </span>
                          </td>
                          <td className="table-cell font-mono text-[11.5px]">{finding.source}</td>
                          <td className="table-cell text-[11.5px]">
                            {humanizeKey(finding.verification_status)}
                          </td>
                          <td className="table-cell">
                            <ConfidenceMeter value={finding.confidence} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        ) : null}
      </Modal>
    </>
  );
}

function PreviewMetric({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="rounded border border-border px-2.5 py-2">
      <div className="text-[10.5px] font-medium uppercase tracking-wide text-muted">{label}</div>
      <div className="mt-1.5 text-[13px]">{value}</div>
    </div>
  );
}
