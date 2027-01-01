import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Circle,
  Clock,
  Loader2,
  MinusCircle,
  SkipForward,
  WifiOff,
  XCircle,
} from "lucide-react";
import {
  forwardRef,
  useEffect,
  useId,
  useRef,
  type ButtonHTMLAttributes,
  type HTMLAttributes,
  type InputHTMLAttributes,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
  type SelectHTMLAttributes,
} from "react";
import { cn, formatConfidence, MODULE_STATUS_LABEL, INVESTIGATION_STATUS_LABEL } from "@/lib/utils";
import type { InvestigationStatus, ModuleStatus } from "@/types/api";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "subtle";
type Size = "sm" | "md" | "icon";

const variantClass: Record<Variant, string> = {
  primary:
    "bg-accent text-accent-foreground hover:bg-accent/90 border border-transparent shadow-panel",
  secondary:
    "bg-surface text-foreground border border-border hover:bg-surfaceMuted",
  ghost: "bg-transparent text-foreground hover:bg-surfaceMuted border border-transparent",
  danger: "bg-danger text-white hover:bg-danger/90 border border-transparent",
  subtle: "bg-surfaceMuted text-foreground border border-border hover:border-borderStrong",
};

const sizeClass: Record<Size, string> = {
  sm: "h-7 px-2.5 text-[12px] gap-1.5 rounded",
  md: "h-8 px-3 text-[13px] gap-1.5 rounded",
  icon: "h-8 w-8 justify-center rounded",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { className, variant = "secondary", size = "md", type = "button", ...props },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      className={cn(
        "inline-flex select-none items-center justify-center whitespace-nowrap font-medium transition-colors disabled:pointer-events-none disabled:opacity-50",
        variantClass[variant],
        sizeClass[size],
        className,
      )}
      {...props}
    />
  );
});

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  function Input({ className, ...props }, ref) {
    return (
      <input
        ref={ref}
        className={cn(
          "h-8 w-full rounded border border-border bg-surface px-2.5 text-[13px] text-foreground placeholder:text-muted/80 hover:border-borderStrong focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20 disabled:opacity-60",
          className,
        )}
        {...props}
      />
    );
  },
);

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  function Select({ className, children, ...props }, ref) {
    return (
      <select
        ref={ref}
        className={cn(
          "h-8 w-full rounded border border-border bg-surface px-2 text-[13px] text-foreground focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20",
          className,
        )}
        {...props}
      >
        {children}
      </select>
    );
  },
);

type BadgeTone = "neutral" | "accent" | "success" | "warning" | "danger" | "info";

const badgeTone: Record<BadgeTone, string> = {
  neutral: "border-border bg-surfaceMuted text-muted",
  accent: "border-accent/20 bg-accent-soft text-accent",
  success: "border-success/20 bg-success-soft text-success",
  warning: "border-warning/25 bg-warning-soft text-warning",
  danger: "border-danger/20 bg-danger-soft text-danger",
  info: "border-info/20 bg-info-soft text-info",
};

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: BadgeTone;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-medium leading-4",
        badgeTone[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

const statusConfig: Record<
  string,
  { label: string; tone: BadgeTone; icon: typeof Circle; spin?: boolean }
> = {
  pending: { label: "Pending", tone: "neutral", icon: Circle },
  running: { label: "Running", tone: "accent", icon: Loader2, spin: true },
  completed: { label: "Completed", tone: "success", icon: CheckCircle2 },
  partial: { label: "Partial", tone: "warning", icon: AlertTriangle },
  failed: { label: "Failed", tone: "danger", icon: XCircle },
  cancelled: { label: "Cancelled", tone: "neutral", icon: Ban },
  no_results: { label: "No results", tone: "neutral", icon: MinusCircle },
  skipped: { label: "Skipped", tone: "neutral", icon: SkipForward },
  rate_limited: { label: "Rate limited", tone: "warning", icon: Clock },
  timeout: { label: "Timed out", tone: "warning", icon: Clock },
  unavailable: { label: "Unavailable", tone: "neutral", icon: WifiOff },
};

export function StatusBadge({
  status,
  kind = "module",
  className,
}: {
  status: InvestigationStatus | ModuleStatus | string;
  kind?: "investigation" | "module";
  className?: string;
}) {
  const config =
    statusConfig[status] ?? { label: status, tone: "neutral" as BadgeTone, icon: Circle };
  const label =
    kind === "investigation"
      ? INVESTIGATION_STATUS_LABEL[status as InvestigationStatus] ?? config.label
      : MODULE_STATUS_LABEL[status as ModuleStatus] ?? config.label;
  const Icon = config.icon;
  return (
    <Badge tone={config.tone} className={className}>
      <Icon size={12} className={config.spin ? "animate-spin" : undefined} aria-hidden />
      {label}
    </Badge>
  );
}

export function Panel({
  className,
  children,
  ...props
}: HTMLAttributes<HTMLDivElement> & { children: ReactNode }) {
  return (
    <div
      className={cn("rounded-md border border-border bg-surface shadow-panel", className)}
      {...props}
    >
      {children}
    </div>
  );
}

export function PageHeader({
  title,
  description,
  actions,
  eyebrow,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  eyebrow?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow ? (
          <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-muted">
            {eyebrow}
          </div>
        ) : null}
        <h1 className="text-[22px] font-semibold leading-tight tracking-[-0.01em] text-foreground">
          {title}
        </h1>
        {description ? (
          <p className="mt-1 max-w-2xl text-[13px] text-muted">{description}</p>
        ) : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function PanelHeader({
  title,
  description,
  actions,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex items-center justify-between gap-3 border-b border-border px-4 py-3",
        className,
      )}
    >
      <div className="min-w-0">
        <h2 className="text-[13px] font-semibold text-foreground">{title}</h2>
        {description ? <p className="mt-0.5 text-[12px] text-muted">{description}</p> : null}
      </div>
      {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon?: ReactNode;
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center px-6 py-12 text-center",
        className,
      )}
    >
      {icon ? (
        <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-md border border-border bg-surfaceMuted text-muted">
          {icon}
        </div>
      ) : null}
      <h3 className="text-[13px] font-semibold text-foreground">{title}</h3>
      {description ? (
        <p className="mt-1 max-w-sm text-[12px] leading-relaxed text-muted">{description}</p>
      ) : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

export function ConfidenceMeter({
  value,
  showLabel = true,
  className,
}: {
  value?: number | null;
  showLabel?: boolean;
  className?: string;
}) {
  const hasValue = typeof value === "number" && Number.isFinite(value);
  const safe = hasValue ? Math.max(0, Math.min(1, value)) : 0;
  const color = !hasValue
    ? "bg-surfaceMuted"
    : safe >= 0.8
      ? "bg-success"
      : safe >= 0.5
        ? "bg-accent"
        : "bg-warning";
  return (
    <span
      className={cn("inline-flex items-center gap-2", className)}
      title="Evidence confidence"
      role="meter"
      aria-label="Evidence confidence"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={hasValue ? Math.round(safe * 100) : undefined}
      aria-valuetext={hasValue ? formatConfidence(value) : "Not available"}
    >
      <span className="h-1.5 w-14 overflow-hidden rounded-full bg-surfaceMuted" aria-hidden>
        <span className={cn("block h-full rounded-full", color)} style={{ width: `${safe * 100}%` }} />
      </span>
      {showLabel ? (
        <span className="tabular font-mono text-[11px] text-muted">{formatConfidence(value)}</span>
      ) : null}
    </span>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded bg-surfaceMuted", className)} />;
}

export function ErrorBanner({
  message,
  onRetry,
  className,
}: {
  message: string;
  onRetry?: () => void;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "flex items-start justify-between gap-3 rounded-md border border-danger/25 bg-danger-soft px-3 py-2 text-[12px] text-danger",
        className,
      )}
    >
      <span className="flex items-start gap-2">
        <AlertTriangle size={14} className="mt-0.5 shrink-0" aria-hidden />
        <span>{message}</span>
      </span>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="shrink-0 font-medium underline underline-offset-2 hover:no-underline"
        >
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function Tabs({
  tabs,
  value,
  onChange,
  className,
}: {
  tabs: { value: string; label: string; count?: number }[];
  value: string;
  onChange: (value: string) => void;
  className?: string;
}) {
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  function handleKeyDown(event: ReactKeyboardEvent<HTMLButtonElement>, index: number) {
    const last = tabs.length - 1;
    let next: number | null = null;
    if (event.key === "ArrowRight") next = index >= last ? 0 : index + 1;
    else if (event.key === "ArrowLeft") next = index <= 0 ? last : index - 1;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = last;
    if (next == null) return;
    event.preventDefault();
    const target = tabs[next];
    if (!target) return;
    onChange(target.value);
    tabRefs.current[next]?.focus();
  }

  return (
    <div
      role="tablist"
      aria-orientation="horizontal"
      className={cn("flex items-center gap-1 border-b border-border", className)}
    >
      {tabs.map((tab, index) => {
        const active = tab.value === value;
        return (
          <button
            key={tab.value}
            ref={(element) => {
              tabRefs.current[index] = element;
            }}
            role="tab"
            aria-selected={active}
            tabIndex={active ? 0 : -1}
            type="button"
            onClick={() => onChange(tab.value)}
            onKeyDown={(event) => handleKeyDown(event, index)}
            className={cn(
              "relative -mb-px inline-flex items-center gap-1.5 border-b-2 px-3 py-2 text-[13px] font-medium transition-colors",
              active
                ? "border-accent text-foreground"
                : "border-transparent text-muted hover:text-foreground",
            )}
          >
            {tab.label}
            {tab.count != null ? (
              <span className="tabular rounded bg-surfaceMuted px-1.5 py-0.5 font-mono text-[10px] text-muted">
                {tab.count}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}

export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  wide,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
}) {
  const titleId = useId();
  const descriptionId = useId();
  const dialogRef = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    if (!open) return;
    const previouslyFocused =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const focusableSelector =
      'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

    const focusTimer = window.setTimeout(() => {
      const container = dialogRef.current;
      if (!container) return;
      const first = container.querySelector<HTMLElement>(focusableSelector);
      (first ?? container).focus();
    }, 0);

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
        return;
      }
      if (event.key !== "Tab") return;
      const container = dialogRef.current;
      if (!container) return;
      const focusable = Array.from(
        container.querySelectorAll<HTMLElement>(focusableSelector),
      ).filter((element) => !element.hasAttribute("disabled"));
      if (focusable.length === 0) {
        event.preventDefault();
        container.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const activeElement = document.activeElement;
      if (event.shiftKey) {
        if (activeElement === first || !container.contains(activeElement)) {
          event.preventDefault();
          last.focus();
        }
      } else if (activeElement === last || !container.contains(activeElement)) {
        event.preventDefault();
        first.focus();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearTimeout(focusTimer);
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
      previouslyFocused?.focus();
    };
  }, [open]);

  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/35 p-4"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onCloseRef.current();
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descriptionId : undefined}
        tabIndex={-1}
        className={cn(
          "max-h-[88vh] w-full overflow-hidden rounded-lg border border-border bg-surface shadow-overlay focus:outline-none",
          wide ? "max-w-3xl" : "max-w-lg",
        )}
      >
        <div className="flex items-start justify-between gap-4 border-b border-border px-4 py-3">
          <div>
            <h2 id={titleId} className="text-[14px] font-semibold text-foreground">
              {title}
            </h2>
            {description ? (
              <p id={descriptionId} className="mt-0.5 text-[12px] text-muted">
                {description}
              </p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1 text-muted hover:bg-surfaceMuted hover:text-foreground"
            aria-label="Close dialog"
          >
            <XCircle size={16} />
          </button>
        </div>
        <div className="scrollbar-thin max-h-[65vh] overflow-y-auto px-4 py-4">{children}</div>
        {footer ? (
          <div className="flex items-center justify-end gap-2 border-t border-border bg-surfaceMuted/40 px-4 py-3">
            {footer}
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function KeyValue({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[110px_1fr] gap-3 py-1.5 text-[12px]">
      <dt className="text-muted">{label}</dt>
      <dd className="min-w-0 break-words text-foreground">{children}</dd>
    </div>
  );
}
