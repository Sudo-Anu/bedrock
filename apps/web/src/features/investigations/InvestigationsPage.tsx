import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Plus,
  Search,
  SearchX,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  Button,
  ConfidenceMeter,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Panel,
  Select,
  Skeleton,
  StatusBadge,
} from "@/components/ui";
import { InputTypeIcon } from "@/components/InputTypeIcon";
import { api } from "@/lib/api";
import { cn, formatDateTime, INPUT_TYPES, inputTypeLabel } from "@/lib/utils";
import type { Investigation } from "@/types/api";

type SortKey = "value" | "status" | "evidence_count" | "overall_confidence" | "created_at";

const PAGE_SIZE = 10;

export function InvestigationsPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [items, setItems] = useState<Investigation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState(searchParams.get("q") ?? "");
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [sortKey, setSortKey] = useState<SortKey>("created_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);

  async function load() {
    setError(null);
    setLoading(true);
    try {
      setItems(await api.listInvestigations());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load investigations.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  useEffect(() => {
    setQuery(searchParams.get("q") ?? "");
    setPage(1);
  }, [searchParams]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const list = items.filter((item) => {
      if (typeFilter !== "all" && item.input_type !== typeFilter) return false;
      if (statusFilter !== "all" && item.status !== statusFilter) return false;
      if (needle) {
        return (
          item.value.toLowerCase().includes(needle) ||
          item.id.toLowerCase().includes(needle) ||
          item.selected_modules.some((m) => m.includes(needle))
        );
      }
      return true;
    });
    const sorted = [...list].sort((a, b) => {
      let left: string | number;
      let right: string | number;
      if (sortKey === "evidence_count") {
        left = a.evidence_count ?? 0;
        right = b.evidence_count ?? 0;
      } else if (sortKey === "overall_confidence") {
        left = a.overall_confidence ?? 0;
        right = b.overall_confidence ?? 0;
      } else if (sortKey === "created_at") {
        left = new Date(a.created_at).getTime();
        right = new Date(b.created_at).getTime();
      } else {
        left = a[sortKey] ?? "";
        right = b[sortKey] ?? "";
      }
      if (left < right) return sortDir === "asc" ? -1 : 1;
      if (left > right) return sortDir === "asc" ? 1 : -1;
      return 0;
    });
    return sorted;
  }, [items, query, typeFilter, statusFilter, sortKey, sortDir]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const pageItems = filtered.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);

  useEffect(() => {
    if (page > pageCount) setPage(pageCount);
  }, [page, pageCount]);

  function toggleSort(key: SortKey) {
    if (key === sortKey) {
      setSortDir((dir) => (dir === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir(key === "created_at" ? "desc" : "asc");
    }
  }

  function SortIcon({ column }: { column: SortKey }) {
    if (sortKey !== column) return <ArrowUpDown size={12} className="text-muted/60" aria-hidden />;
    return sortDir === "asc" ? (
      <ArrowUp size={12} aria-hidden />
    ) : (
      <ArrowDown size={12} aria-hidden />
    );
  }

  function clearFilters() {
    setQuery("");
    setTypeFilter("all");
    setStatusFilter("all");
    setSearchParams({});
    setPage(1);
  }

  function updateQuery(value: string) {
    setQuery(value);
    setPage(1);
    if (value) setSearchParams({ q: value }, { replace: true });
    else setSearchParams({}, { replace: true });
  }

  const hasFilters = Boolean(query || typeFilter !== "all" || statusFilter !== "all");

  return (
    <>
      <PageHeader
        title="Investigations"
        description="All investigations with execution status, evidence counts, and confidence."
        actions={
          <Button variant="primary" onClick={() => navigate("/investigations/new")}>
            <Plus size={14} aria-hidden />
            New investigation
          </Button>
        }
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
              onChange={(event) => updateQuery(event.target.value)}
              placeholder="Filter by value, ID, or module…"
              aria-label="Filter investigations"
              className="h-8 w-full rounded border border-border bg-surface pl-8 pr-2.5 text-[13px] placeholder:text-muted/80 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
            />
          </div>
          <Select
            value={typeFilter}
            onChange={(event) => {
              setTypeFilter(event.target.value);
              setPage(1);
            }}
            aria-label="Filter by input type"
            className="w-[132px]"
          >
            <option value="all">All types</option>
            {INPUT_TYPES.map((type) => (
              <option key={type.value} value={type.value}>
                {type.label}
              </option>
            ))}
          </Select>
          <Select
            value={statusFilter}
            onChange={(event) => {
              setStatusFilter(event.target.value);
              setPage(1);
            }}
            aria-label="Filter by status"
            className="w-[142px]"
          >
            <option value="all">All statuses</option>
            <option value="pending">Pending</option>
            <option value="running">Running</option>
            <option value="completed">Completed</option>
            <option value="partial">Partial</option>
            <option value="failed">Failed</option>
            <option value="cancelled">Cancelled</option>
          </Select>
          {hasFilters ? (
            <Button variant="ghost" size="sm" onClick={clearFilters}>
              Clear filters
            </Button>
          ) : null}
          <Button variant="ghost" size="sm" onClick={() => void load()} className="ml-auto">
            Refresh
          </Button>
        </div>

        {loading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 5 }).map((_, index) => (
              <Skeleton key={index} className="h-9 w-full" />
            ))}
          </div>
        ) : pageItems.length === 0 ? (
          <EmptyState
            icon={<SearchX size={16} />}
            title={hasFilters ? "No matching investigations" : "No investigations yet"}
            description={
              hasFilters
                ? "Try a different search term, type, or status filter."
                : "Create an investigation to route an input through the relevant modules."
            }
            action={
              hasFilters ? (
                <Button variant="secondary" size="sm" onClick={clearFilters}>
                  Clear filters
                </Button>
              ) : (
                <Button variant="primary" size="sm" onClick={() => navigate("/investigations/new")}>
                  <Plus size={13} aria-hidden />
                  New investigation
                </Button>
              )
            }
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse">
                <thead>
                  <tr>
                    <th className="table-header">
                      <button
                        type="button"
                        onClick={() => toggleSort("value")}
                        className="inline-flex items-center gap-1 hover:text-foreground"
                      >
                        Input
                        <SortIcon column="value" />
                      </button>
                    </th>
                    <th className="table-header">Mode</th>
                    <th className="table-header">
                      <button
                        type="button"
                        onClick={() => toggleSort("status")}
                        className="inline-flex items-center gap-1 hover:text-foreground"
                      >
                        Status
                        <SortIcon column="status" />
                      </button>
                    </th>
                    <th className="table-header">
                      <button
                        type="button"
                        onClick={() => toggleSort("evidence_count")}
                        className="inline-flex items-center gap-1 hover:text-foreground"
                      >
                        Findings
                        <SortIcon column="evidence_count" />
                      </button>
                    </th>
                    <th className="table-header">
                      <button
                        type="button"
                        onClick={() => toggleSort("overall_confidence")}
                        className="inline-flex items-center gap-1 hover:text-foreground"
                      >
                        Confidence
                        <SortIcon column="overall_confidence" />
                      </button>
                    </th>
                    <th className="table-header">Modules</th>
                    <th className="table-header">
                      <button
                        type="button"
                        onClick={() => toggleSort("created_at")}
                        className="inline-flex items-center gap-1 hover:text-foreground"
                      >
                        Created
                        <SortIcon column="created_at" />
                      </button>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {pageItems.map((item) => (
                    <tr
                      key={item.id}
                      className="cursor-pointer transition-colors hover:bg-surfaceMuted/50"
                      onClick={() => navigate(`/investigations/${item.id}`)}
                    >
                      <td className="table-cell max-w-[300px]">
                        <Link
                          to={`/investigations/${item.id}`}
                          onClick={(event) => event.stopPropagation()}
                          className="flex items-center gap-2 font-medium text-foreground hover:text-accent"
                        >
                          <InputTypeIcon type={item.input_type} className="shrink-0 text-muted" />
                          <span className="truncate font-mono text-[12px]">{item.value}</span>
                        </Link>
                        <div className="mt-0.5 pl-[22px] text-[11px] text-muted">
                          {inputTypeLabel(item.input_type)}
                        </div>
                      </td>
                      <td className="table-cell">
                        <span className="capitalize text-muted">{item.mode}</span>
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
                      <td className="table-cell">
                        <span
                          className="tabular font-mono text-[12px] text-muted"
                          title={item.selected_modules.join(", ")}
                        >
                          {item.selected_modules.length}
                        </span>
                      </td>
                      <td className="table-cell whitespace-nowrap text-muted">
                        {formatDateTime(item.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5">
              <span className="text-[12px] text-muted">
                Showing{" "}
                <span className="tabular font-mono">
                  {(currentPage - 1) * PAGE_SIZE + 1}–
                  {Math.min(currentPage * PAGE_SIZE, filtered.length)}
                </span>{" "}
                of <span className="tabular font-mono">{filtered.length}</span>
              </span>
              <div className="flex items-center gap-1">
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={currentPage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  aria-label="Previous page"
                >
                  <ChevronLeft size={14} />
                </Button>
                <span className={cn("tabular px-2 font-mono text-[11px] text-muted")}>
                  {currentPage} / {pageCount}
                </span>
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={currentPage >= pageCount}
                  onClick={() => setPage((p) => Math.min(pageCount, p + 1))}
                  aria-label="Next page"
                >
                  <ChevronRight size={14} />
                </Button>
              </div>
            </div>
          </>
        )}
      </Panel>
    </>
  );
}
