import { Boxes, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  ConfidenceMeter,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Panel,
  PanelHeader,
  Select,
  Skeleton,
} from "@/components/ui";
import { InputTypeIcon } from "@/components/InputTypeIcon";
import { api } from "@/lib/api";
import {
  formatDateTime,
  humanizeKey,
  inputTypeLabel,
  relativeTime,
} from "@/lib/utils";
import type { EvidenceItem, Investigation, Report } from "@/types/api";

interface EntityOccurrence {
  evidence: EvidenceItem | null;
  investigation: Investigation;
  primary: boolean;
}

interface EntityRecord {
  key: string;
  type: string;
  value: string;
  occurrences: EntityOccurrence[];
  sources: Set<string>;
  lastSeen: string;
}

const EVIDENCE_ENTITY_TYPE: Record<string, string> = {
  public_username_association: "username",
  public_profile: "public_profile",
  public_avatar_reference: "public_avatar_reference",
  display_name: "display_name",
  pgp_identity: "pgp_identity",
  public_repository_reference: "public_repository_reference",
  breach_metadata: "breach_metadata",
  email_identity: "email",
  username: "username",
};

function normalize(type: string, value: string) {
  const trimmed = value.trim();
  if (type === "phone_number") return trimmed.replace(/[^\d+]/g, "");
  if (
    [
      "email",
      "email_identity",
      "domain",
      "username",
      "public_username_association",
    ].includes(type)
  ) {
    return trimmed.toLowerCase();
  }
  if (
    ["public_profile", "public_avatar_reference", "public_repository_reference"].includes(type)
  ) {
    return trimmed.replace(/\/+$/, "").toLowerCase();
  }
  return trimmed.toLowerCase();
}

function buildEntities(investigations: Investigation[], reports: Map<string, Report>): EntityRecord[] {
  const map = new Map<string, EntityRecord>();

  function add(type: string, value: string, occurrence: EntityOccurrence) {
    const key = `${type}:${normalize(type, value)}`;
    let record = map.get(key);
    if (!record) {
      record = {
        key,
        type,
        value,
        occurrences: [],
        sources: new Set<string>(),
        lastSeen: occurrence.investigation.created_at,
      };
      map.set(key, record);
    }
    record.occurrences.push(occurrence);
    if (occurrence.evidence) {
      record.sources.add(occurrence.evidence.source);
      if (
        new Date(occurrence.evidence.observed_at).getTime() >
        new Date(record.lastSeen).getTime()
      ) {
        record.lastSeen = occurrence.evidence.observed_at;
      }
    }
  }

  investigations.forEach((investigation) => {
    const inputEntityType =
      investigation.input_type === "phone"
        ? "phone_number"
        : investigation.input_type === "image"
          ? "image_file"
          : investigation.input_type;
    add(inputEntityType, investigation.value, {
      evidence: null,
      investigation,
      primary: true,
    });
    const report = reports.get(investigation.id);
    report?.findings.forEach((evidence) => {
      const entityType = EVIDENCE_ENTITY_TYPE[evidence.evidence_type] ?? evidence.evidence_type;
      add(entityType, evidence.value, {
        evidence,
        investigation,
        primary: false,
      });
    });
  });

  return Array.from(map.values()).sort(
    (a, b) =>
      b.occurrences.length - a.occurrences.length ||
      new Date(b.lastSeen).getTime() - new Date(a.lastSeen).getTime(),
  );
}

export function EntitiesPage() {
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [reports, setReports] = useState<Map<string, Report>>(new Map());
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState("all");
  const [selectedKey, setSelectedKey] = useState<string | null>(null);

  async function load() {
    setError(null);
    setLoading(true);
    try {
      const items = await api.listInvestigations();
      setInvestigations(items);
      const resultMap = new Map<string, Report>();
      const withFindings = items.filter((item) => (item.evidence_count ?? 0) > 0);
      const settled = await Promise.allSettled(
        withFindings.map(async (item) => {
          const report = await api.getResults(item.id);
          resultMap.set(item.id, report);
        }),
      );
      const failedCount = settled.filter((entry) => entry.status === "rejected").length;
      if (failedCount > 0) {
        setError(
          failedCount === withFindings.length
            ? "Could not load evidence for entity extraction."
            : `Some investigation results could not be loaded (${failedCount} of ${withFindings.length}). Entity data may be incomplete.`,
        );
      }
      setReports(resultMap);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load entities.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  const entities = useMemo(() => buildEntities(investigations, reports), [investigations, reports]);

  const types = useMemo(
    () => Array.from(new Set(entities.map((entity) => entity.type))).sort(),
    [entities],
  );

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return entities.filter((entity) => {
      if (typeFilter !== "all" && entity.type !== typeFilter) return false;
      if (!needle) return true;
      return (
        entity.value.toLowerCase().includes(needle) ||
        entity.type.toLowerCase().includes(needle) ||
        Array.from(entity.sources).some((source) => source.includes(needle))
      );
    });
  }, [entities, query, typeFilter]);

  const selected = useMemo(
    () => entities.find((entity) => entity.key === selectedKey) ?? null,
    [entities, selectedKey],
  );

  useEffect(() => {
    if (filtered.length > 0 && !filtered.some((entity) => entity.key === selectedKey)) {
      setSelectedKey(filtered[0].key);
    } else if (filtered.length === 0) {
      setSelectedKey(null);
    }
  }, [filtered, selectedKey]);

  return (
    <>
      <PageHeader
        title="Entities"
        description="Identifiers and evidence-backed relationships extracted from investigation results."
      />

      {error ? <ErrorBanner message={error} onRetry={() => void load()} className="mb-4" /> : null}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <Panel className="min-w-0">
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
                placeholder="Filter entities by value, type, or source…"
                aria-label="Filter entities"
                className="h-8 w-full rounded border border-border bg-surface pl-8 pr-2.5 text-[13px] placeholder:text-muted/80 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
              />
            </div>
            <Select
              value={typeFilter}
              onChange={(event) => setTypeFilter(event.target.value)}
              aria-label="Filter by entity type"
              className="w-[170px]"
            >
              <option value="all">All entity types</option>
              {types.map((type) => (
                <option key={type} value={type}>
                  {humanizeKey(type)}
                </option>
              ))}
            </Select>
            <span className="whitespace-nowrap text-[12px] text-muted">
              <span className="tabular font-mono">{filtered.length}</span> entities
            </span>
          </div>

          {loading ? (
            <div className="space-y-2 p-4">
              {Array.from({ length: 6 }).map((_, index) => (
                <Skeleton key={index} className="h-9 w-full" />
              ))}
            </div>
          ) : filtered.length === 0 ? (
            <EmptyState
              icon={<Boxes size={16} />}
              title={entities.length === 0 ? "No entities yet" : "No matching entities"}
              description={
                entities.length === 0
                  ? "Run an investigation with findings to see extracted entities and their source relationships."
                  : "Adjust or clear the filters to see extracted entities."
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse">
                <thead>
                  <tr>
                    <th className="table-header">Type</th>
                    <th className="table-header">Value</th>
                    <th className="table-header">Evidence</th>
                    <th className="table-header">Sources</th>
                    <th className="table-header">Last observed</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((entity) => {
                    const evidenceOccurrences = entity.occurrences.filter((o) => o.evidence);
                    const active = entity.key === selectedKey;
                    const sourceList = Array.from(entity.sources);
                    return (
                      <tr
                        key={entity.key}
                        onClick={() => setSelectedKey(entity.key)}
                        className={`cursor-pointer transition-colors ${
                          active ? "bg-accent-soft/60" : "hover:bg-surfaceMuted/50"
                        }`}
                      >
                        <td className="table-cell whitespace-nowrap">
                          <span className="inline-flex items-center gap-1.5 text-muted">
                            {["email", "domain", "username", "phone_number", "image_file"].includes(
                              entity.type,
                            ) ? (
                              <InputTypeIcon
                                type={
                                  entity.type === "phone_number"
                                    ? "phone"
                                    : entity.type === "image_file"
                                      ? "image"
                                      : entity.type
                                }
                              />
                            ) : null}
                            <span className="text-[12px]">{humanizeKey(entity.type)}</span>
                          </span>
                        </td>
                        <td className="table-cell max-w-[280px]">
                          <button
                            type="button"
                            onClick={(event) => {
                              event.stopPropagation();
                              setSelectedKey(entity.key);
                            }}
                            className="block max-w-full truncate text-left font-mono text-[12px] text-foreground hover:text-accent"
                            title={entity.value}
                          >
                            {entity.value}
                          </button>
                        </td>
                        <td className="table-cell tabular font-mono text-[12px]">
                          {evidenceOccurrences.length}
                        </td>
                        <td className="table-cell">
                          <span
                            className="flex flex-wrap gap-1"
                            title={sourceList.length > 0 ? sourceList.join(", ") : undefined}
                          >
                            {sourceList.slice(0, 3).map((source) => (
                              <Badge key={source} tone="neutral" className="font-mono">
                                {source}
                              </Badge>
                            ))}
                            {sourceList.length > 3 ? (
                              <Badge tone="neutral" className="font-mono">
                                +{sourceList.length - 3}
                              </Badge>
                            ) : null}
                            {sourceList.length === 0 ? (
                              <span className="text-[12px] text-muted">Input only</span>
                            ) : null}
                          </span>
                        </td>
                        <td className="table-cell whitespace-nowrap text-[12px] text-muted">
                          {relativeTime(entity.lastSeen)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        <Panel className="min-w-0 self-start xl:sticky xl:top-[68px]">
          <PanelHeader title="Entity detail" description="Identifiers and linked evidence." />
          {!selected ? (
            <EmptyState
              icon={<Boxes size={16} />}
              title="No entity selected"
              description="Select an entity row to inspect its identifiers and evidence-backed relationships."
            />
          ) : (
            <div className="space-y-4 p-3.5">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                  {humanizeKey(selected.type)}
                </div>
                <div className="mt-1 break-all font-mono text-[13px] text-foreground">
                  {selected.value}
                </div>
                <div className="mt-1 text-[11.5px] text-muted">
                  Last observed {formatDateTime(selected.lastSeen)}
                </div>
              </div>

              <div>
                <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
                  Known identifiers
                </h3>
                <div className="rounded border border-border">
                  <div className="flex items-center justify-between gap-2 border-b border-border px-2.5 py-1.5 text-[11.5px]">
                    <span className="text-muted">Type</span>
                    <span className="text-foreground">{humanizeKey(selected.type)}</span>
                  </div>
                  <div className="flex items-center justify-between gap-2 px-2.5 py-1.5 text-[11.5px]">
                    <span className="text-muted">Investigations</span>
                    <span className="tabular font-mono text-foreground">
                      {new Set(selected.occurrences.map((o) => o.investigation.id)).size}
                    </span>
                  </div>
                </div>
              </div>

              <div>
                <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">
                  Evidence relationships ({selected.occurrences.filter((o) => o.evidence).length})
                </h3>
                <ul className="space-y-2">
                  {selected.occurrences.length > 0 ? (
                    selected.occurrences.map((occurrence, index) => (
                      <li
                        key={`${occurrence.investigation.id}-${index}`}
                        className="rounded border border-border px-2.5 py-2"
                      >
                        {occurrence.evidence ? (
                          <>
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-[11.5px] text-foreground">
                                {occurrence.evidence.source}
                              </span>
                              <ConfidenceMeter value={occurrence.evidence.confidence} />
                            </div>
                            <p className="mt-1 text-[11px] text-muted">
                              {humanizeKey(occurrence.evidence.evidence_type)} ·{" "}
                              {humanizeKey(occurrence.evidence.verification_status)} ·{" "}
                              {relativeTime(occurrence.evidence.observed_at)}
                            </p>
                            {occurrence.evidence.source_url ? (
                              <a
                                href={occurrence.evidence.source_url}
                                target="_blank"
                                rel="noreferrer noopener"
                                className="mt-1 block truncate text-[11px] text-accent hover:underline"
                              >
                                {occurrence.evidence.source_url}
                              </a>
                            ) : null}
                          </>
                        ) : (
                          <p className="text-[11.5px] text-muted">
                            Submitted as {inputTypeLabel(occurrence.investigation.input_type)} input
                          </p>
                        )}
                        <Link
                          to={`/investigations/${occurrence.investigation.id}`}
                          className="mt-1.5 inline-block font-mono text-[11px] text-accent hover:underline"
                        >
                          {occurrence.investigation.value}
                        </Link>
                      </li>
                    ))
                  ) : (
                    <li className="text-[12px] text-muted">No linked evidence.</li>
                  )}
                </ul>
              </div>
            </div>
          )}
        </Panel>
      </div>
    </>
  );
}
