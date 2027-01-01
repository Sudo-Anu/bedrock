import { ArrowRight, Check, Info, ListChecks, Play, ShieldAlert } from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Panel,
  PanelHeader,
  Skeleton,
} from "@/components/ui";
import { InputTypeIcon } from "@/components/InputTypeIcon";
import {
  isModuleEnabled,
  useGeneralPreferences,
  useModuleOverrides,
} from "@/hooks/usePreferences";
import { api } from "@/lib/api";
import { cn, INPUT_TYPES, inputPlaceholder, inputTypeLabel } from "@/lib/utils";
import type { InputType, InvestigationMode, ModuleInfo } from "@/types/api";

const MODES: { value: InvestigationMode; label: string; description: string }[] = [
  {
    value: "quick",
    label: "Quick",
    description: "Low-cost, high-signal modules only.",
  },
  {
    value: "standard",
    label: "Standard",
    description: "All enabled modules appropriate to this input type.",
  },
  {
    value: "custom",
    label: "Custom",
    description: "Choose exactly which available modules to run.",
  },
];

function validate(type: InputType, raw: string): string | null {
  const value = raw.trim();
  if (!value) return "Value is required.";
  if (value.length > 512) return "Value is too long (max 512 characters).";
  if (type === "email") {
    return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value)
      ? null
      : "Enter a valid email address, for example analyst@example.com.";
  }
  if (type === "domain") {
    return /^(?!-)[a-zA-Z0-9-]{1,63}(?<!-)(\.(?!-)[a-zA-Z0-9-]{1,63}(?<!-))+$/.test(value)
      ? null
      : "Enter a valid domain, for example example.com.";
  }
  if (type === "username") {
    return /^[a-zA-Z0-9_.-]{2,64}$/.test(value)
      ? null
      : "Usernames may contain letters, numbers, dots, dashes and underscores (2–64 chars).";
  }
  if (type === "nickname") {
    return /^[a-zA-Z0-9_.\-\s]{1,64}$/.test(value) && !/[\r\n\t]/.test(value)
      ? null
      : "Nicknames may contain letters, numbers, spaces, dots, dashes and underscores (max 64 chars).";
  }
  if (type === "name") {
    return value.length >= 2 && value.length <= 256 && !/[\r\n\t]/.test(value)
      ? null
      : "Enter a full name (2–256 characters, single line).";
  }
  if (type === "phone") {
    const digits = value.replace(/\D/g, "");
    return /^\+?[0-9\s().-]{6,24}$/.test(value) && digits.length >= 7
      ? null
      : "Enter a phone number in international format, for example +14155550123.";
  }
  if (type === "image") {
    return value.length >= 3 ? null : "Provide an image filename or reference.";
  }
  return null;
}

export function NewInvestigationPage() {
  const navigate = useNavigate();
  const [preferences] = useGeneralPreferences();
  const [moduleOverrides] = useModuleOverrides();
  const showDemoLabels = preferences.showDemoLabels;
  const [modules, setModules] = useState<ModuleInfo[]>([]);
  const [modulesLoading, setModulesLoading] = useState(true);
  const [modulesError, setModulesError] = useState<string | null>(null);
  const [inputType, setInputType] = useState<InputType>("email");
  const [value, setValue] = useState("");
  const [mode, setMode] = useState<InvestigationMode>("standard");
  const [customModules, setCustomModules] = useState<string[]>([]);
  const [followUsernames, setFollowUsernames] = useState(false);
  const [anchorOrganization, setAnchorOrganization] = useState("");
  const [anchorDomain, setAnchorDomain] = useState("");
  const [anchorFieldKeywords, setAnchorFieldKeywords] = useState("");
  const [anchorKnownHandles, setAnchorKnownHandles] = useState("");
  const [touched, setTouched] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  async function loadModules() {
    setModulesError(null);
    setModulesLoading(true);
    try {
      const items = await api.listModules();
      setModules(items);
      setCustomModules(
        items.filter((m) => m.enabled && m.supported_input_types.includes("email")).map((m) => m.name),
      );
    } catch (err) {
      setModulesError(err instanceof Error ? err.message : "Failed to load modules.");
    } finally {
      setModulesLoading(false);
    }
  }

  useEffect(() => {
    void loadModules();
  }, []);

  const availableModules = useMemo(
    () =>
      modules.filter(
        (m) => isModuleEnabled(m, moduleOverrides) && m.supported_input_types.includes(inputType),
      ),
    [modules, inputType, moduleOverrides],
  );

  useEffect(() => {
    setCustomModules(availableModules.map((m) => m.name));
  }, [availableModules]);

  const plannedModules = useMemo(() => {
    if (mode === "quick") {
      const quick = availableModules.filter((m) => m.cost === "low");
      return quick.length > 0 ? quick : availableModules;
    }
    if (mode === "custom") {
      return availableModules.filter((m) => customModules.includes(m.name));
    }
    return availableModules;
  }, [availableModules, customModules, mode]);

  const validationError = validate(inputType, value);
  const showValidation = touched && Boolean(validationError);
  const canSubmit =
    !validationError && !submitting && !modulesLoading && plannedModules.length > 0;

  function toggleModule(name: string) {
    setCustomModules((current) =>
      current.includes(name) ? current.filter((item) => item !== name) : [...current, name],
    );
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setTouched(true);
    if (!canSubmit) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const options: Record<string, unknown> = {};
      if (inputType === "email" && followUsernames) {
        options.follow_usernames = true;
      }
      if (["username", "nickname", "name", "identity"].includes(inputType)) {
        const anchors: Record<string, unknown> = {};
        if (anchorOrganization.trim()) anchors.organization = anchorOrganization.trim();
        if (anchorDomain.trim()) anchors.domain = anchorDomain.trim();
        const keywords = anchorFieldKeywords
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean);
        if (keywords.length > 0) anchors.field_keywords = keywords;
        const handles = anchorKnownHandles
          .split(",")
          .map((item) => item.trim().replace(/^@/, ""))
          .filter(Boolean);
        if (handles.length > 0) anchors.known_handles = handles;
        if (Object.keys(anchors).length > 0) options.anchors = anchors;
      }
      const created = await api.createInvestigation({
        input_type: inputType,
        value: value.trim(),
        mode,
        modules: plannedModules.map((module) => module.name),
        options,
      });
      navigate(`/investigations/${created.id}`);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Could not start investigation.");
    } finally {
      setSubmitting(false);
    }
  }

  const activeType = INPUT_TYPES.find((item) => item.value === inputType)!;

  return (
    <>
      <PageHeader
        eyebrow="Investigations"
        title="New investigation"
        description="Submit one input. The orchestrator selects only the modules relevant to its type and execution mode."
      />

      <form onSubmit={handleSubmit} noValidate className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-5">
          <Panel>
            <PanelHeader title="1. Input type" description="Choose the category of identifier to investigate." />
            <div className="grid grid-cols-2 gap-2 p-4 sm:grid-cols-4 lg:grid-cols-7">
              {INPUT_TYPES.map((item) => {
                const active = item.value === inputType;
                return (
                  <button
                    key={item.value}
                    type="button"
                    aria-pressed={active}
                    onClick={() => {
                      setInputType(item.value);
                      setValue("");
                      setFollowUsernames(false);
                      setAnchorOrganization("");
                      setAnchorDomain("");
                      setAnchorFieldKeywords("");
                      setAnchorKnownHandles("");
                      setTouched(false);
                      setSubmitError(null);
                    }}
                    className={cn(
                      "flex flex-col items-start gap-1.5 rounded-md border px-3 py-2.5 text-left transition-colors",
                      active
                        ? "border-accent/50 bg-accent-soft text-accent"
                        : "border-border bg-surface text-muted hover:border-borderStrong hover:text-foreground",
                    )}
                  >
                    <InputTypeIcon type={item.value} size={16} />
                    <span className="text-[12.5px] font-medium">{item.label}</span>
                  </button>
                );
              })}
            </div>
            <p className="border-t border-border px-4 py-2.5 text-[12px] text-muted">
              {activeType.hint}
            </p>
          </Panel>

          <Panel>
            <PanelHeader title="2. Target identifier" description="Input is validated before any module runs." />
            <div className="space-y-2 p-4">
              <label htmlFor="investigation-value" className="field-label">
                {activeType.label} value
              </label>
              <div className="relative">
                <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted">
                  <InputTypeIcon type={inputType} />
                </span>
                <input
                  id="investigation-value"
                  value={value}
                  onChange={(event) => setValue(event.target.value)}
                  onBlur={() => setTouched(true)}
                  placeholder={inputPlaceholder(inputType)}
                  autoComplete="off"
                  spellCheck={false}
                  aria-invalid={Boolean(showValidation)}
                  aria-describedby={showValidation ? "value-error" : "value-help"}
                  className={cn(
                    "h-9 w-full rounded border bg-surface pl-8 pr-3 font-mono text-[13px] text-foreground placeholder:font-sans placeholder:text-muted/70 focus:outline-none focus:ring-2",
                    showValidation
                      ? "border-danger focus:border-danger focus:ring-danger/20"
                      : "border-border hover:border-borderStrong focus:border-accent focus:ring-accent/20",
                  )}
                />
              </div>
              {showValidation ? (
                <p id="value-error" className="text-[12px] text-danger">
                  {validationError}
                </p>
              ) : (
                <p id="value-help" className="text-[12px] text-muted">
                  {inputType === "image"
                    ? "Demo build accepts an image filename or reference. File upload processing is not connected."
                    : inputType === "email"
                      ? "Public Gravatar, GitHub, and OpenPGP resolvers run alongside domain checks. Username follow-up is optional below."
                      : ["username", "nickname", "name"].includes(inputType)
                        ? "Uses the unified identity discovery engine. Candidate associations are evidence-backed, never proof of identity."
                        : "Use a public identifier only. Non-email modules in this build return clearly labelled demo output."}
                </p>
              )}
            </div>
          </Panel>

          <Panel>
            <PanelHeader title="3. Execution mode" description="Controls which modules the planner selects." />
            <div className="grid gap-2 p-4 sm:grid-cols-3">
              {MODES.map((item) => {
                const active = item.value === mode;
                return (
                  <label
                    key={item.value}
                    className={cn(
                      "flex cursor-pointer gap-2.5 rounded-md border p-3 transition-colors",
                      active
                        ? "border-accent/50 bg-accent-soft"
                        : "border-border bg-surface hover:border-borderStrong",
                    )}
                  >
                    <input
                      type="radio"
                      name="mode"
                      value={item.value}
                      checked={active}
                      onChange={() => setMode(item.value)}
                      className="mt-0.5 h-3.5 w-3.5 accent-[hsl(var(--accent))]"
                    />
                    <span className="min-w-0">
                      <span
                        className={cn(
                          "block text-[13px] font-medium",
                          active ? "text-accent" : "text-foreground",
                        )}
                      >
                        {item.label}
                      </span>
                      <span className="mt-0.5 block text-[11.5px] leading-snug text-muted">
                        {item.description}
                      </span>
                    </span>
                  </label>
                );
              })}
            </div>

            {["username", "nickname", "name", "identity"].includes(inputType) ? (
              <div className="border-t border-border px-4 py-3">
                <div className="mb-2">
                  <span className="block text-[12.5px] font-medium text-foreground">
                    Optional public anchors
                  </span>
                  <span className="mt-0.5 block text-[11.5px] leading-snug text-muted">
                    Anchors sharpen real-name queries and attribution gates. Use only public
                    information such as a published organization, domain, or known handle.
                  </span>
                </div>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <div className="space-y-1">
                    <label htmlFor="anchor-organization" className="field-label">
                      Organization
                    </label>
                    <input
                      id="anchor-organization"
                      value={anchorOrganization}
                      onChange={(event) => setAnchorOrganization(event.target.value)}
                      placeholder="Acme Corp"
                      autoComplete="off"
                      className="h-8 w-full rounded border border-border bg-surface px-2.5 text-[12.5px] text-foreground placeholder:text-muted/70 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="anchor-domain" className="field-label">
                      Domain
                    </label>
                    <input
                      id="anchor-domain"
                      value={anchorDomain}
                      onChange={(event) => setAnchorDomain(event.target.value)}
                      placeholder="example.dev"
                      autoComplete="off"
                      className="h-8 w-full rounded border border-border bg-surface px-2.5 text-[12.5px] text-foreground placeholder:text-muted/70 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="anchor-keywords" className="field-label">
                      Field keywords (comma-separated)
                    </label>
                    <input
                      id="anchor-keywords"
                      value={anchorFieldKeywords}
                      onChange={(event) => setAnchorFieldKeywords(event.target.value)}
                      placeholder="security, research"
                      autoComplete="off"
                      className="h-8 w-full rounded border border-border bg-surface px-2.5 text-[12.5px] text-foreground placeholder:text-muted/70 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="anchor-handles" className="field-label">
                      Known handles (comma-separated)
                    </label>
                    <input
                      id="anchor-handles"
                      value={anchorKnownHandles}
                      onChange={(event) => setAnchorKnownHandles(event.target.value)}
                      placeholder="ghost_analyst"
                      autoComplete="off"
                      className="h-8 w-full rounded border border-border bg-surface px-2.5 text-[12.5px] text-foreground placeholder:text-muted/70 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
                    />
                  </div>
                </div>
              </div>
            ) : null}

            {inputType === "email" ? (
              <div className="border-t border-border px-4 py-3">
                <label className="flex cursor-pointer items-start gap-2.5">
                  <input
                    type="checkbox"
                    checked={followUsernames}
                    onChange={(event) => setFollowUsernames(event.target.checked)}
                    className="mt-0.5 h-3.5 w-3.5 accent-[hsl(var(--accent))]"
                  />
                  <span className="min-w-0">
                    <span className="block text-[12.5px] font-medium text-foreground">
                      Follow discovered usernames
                    </span>
                    <span className="mt-0.5 block text-[11.5px] leading-snug text-muted">
                      If an email resolver returns a public username association, schedule the
                      username module through the orchestrator. Follow-up findings are labelled
                      inferred, not confirmed.
                    </span>
                  </span>
                </label>
              </div>
            ) : null}

            {mode === "custom" ? (
              <div className="border-t border-border px-4 py-3">
                <div className="mb-2 flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-[12px] font-medium text-foreground">
                    <ListChecks size={14} className="text-muted" />
                    Selected modules ({customModules.filter((name) => availableModules.some((m) => m.name === name)).length}/{availableModules.length})
                  </span>
                  <button
                    type="button"
                    className="text-[11.5px] font-medium text-accent hover:underline"
                    onClick={() => setCustomModules(availableModules.map((m) => m.name))}
                  >
                    Select all
                  </button>
                </div>
                {modulesLoading ? (
                  <Skeleton className="h-10 w-full" />
                ) : (
                  <div className="divide-y divide-border rounded-md border border-border">
                    {availableModules.map((module) => (
                      <label
                        key={module.name}
                        className="flex cursor-pointer items-start gap-2.5 px-3 py-2 hover:bg-surfaceMuted/50"
                      >
                        <input
                          type="checkbox"
                          checked={customModules.includes(module.name)}
                          onChange={() => toggleModule(module.name)}
                          className="mt-0.5 h-3.5 w-3.5 accent-[hsl(var(--accent))]"
                        />
                        <span className="min-w-0 flex-1">
                          <span className="flex flex-wrap items-center gap-1.5">
                            <span className="font-mono text-[12px] text-foreground">{module.name}</span>
                            <Badge tone="neutral">{module.cost}</Badge>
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
                          </span>
                          <span className="mt-0.5 block text-[11.5px] text-muted">
                            {module.description}
                          </span>
                        </span>
                      </label>
                    ))}
                  </div>
                )}
              </div>
            ) : null}
          </Panel>

          {submitError ? <ErrorBanner message={submitError} /> : null}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <Button
              type="button"
              variant="ghost"
              onClick={() => navigate("/investigations")}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              variant="primary"
              disabled={submitting || modulesLoading || plannedModules.length === 0}
            >
              <Play size={13} aria-hidden />
              {submitting ? "Starting…" : `Run ${plannedModules.length} module${plannedModules.length === 1 ? "" : "s"}`}
              <ArrowRight size={13} aria-hidden />
            </Button>
          </div>
        </div>

        <aside className="space-y-4">
          <Panel className="xl:sticky xl:top-[68px]">
            <PanelHeader
              title="Execution plan"
              description={`${inputTypeLabel(inputType)} · ${mode} mode`}
            />
            <div className="p-4">
              {modulesLoading ? (
                <div className="space-y-2">
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-3/4" />
                </div>
              ) : modulesError ? (
                <ErrorBanner message={modulesError} onRetry={() => void loadModules()} />
              ) : plannedModules.length === 0 ? (
                <EmptyState
                  title="No modules selected"
                  description="Select at least one module to run this investigation."
                />
              ) : (
                <ul className="space-y-2.5">
                  {plannedModules.map((module) => (
                    <li key={module.name} className="flex items-start gap-2">
                      <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-success-soft text-success">
                        <Check size={11} aria-hidden />
                      </span>
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-[12px] text-foreground">{module.name}</span>
                          <Badge tone="neutral">{module.cost}</Badge>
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
                        <p className="mt-0.5 text-[11.5px] leading-snug text-muted">
                          {module.description}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
              <div className="mt-4 border-t border-border pt-3 text-[11.5px] text-muted">
                <span className="flex items-center gap-1.5">
                  <Info size={13} aria-hidden />
                  {plannedModules.length} of {availableModules.length} available module
                  {availableModules.length === 1 ? "" : "s"} selected.
                </span>
              </div>
            </div>
          </Panel>

          <Panel className="p-4">
            <div className="mb-2 flex items-center gap-2">
              <ShieldAlert size={14} className="text-warning" />
              <h2 className="text-[12.5px] font-semibold">Scope & limitations</h2>
            </div>
            <ul className="space-y-1.5 text-[12px] leading-relaxed text-muted">
              <li>• Username, nickname, and name inputs use the unified identity discovery engine with documented public APIs.</li>
              <li>• No private accounts, recovery hints, subscriber data, login walls, CAPTCHA bypass, or raw breach credentials are queried.</li>
              <li>• Evidence always retains source, timestamp, verification status, and confidence rationale.</li>
              <li>• Candidate associations are not proof of identity and remain quarantined until corroborated.</li>
            </ul>
          </Panel>
        </aside>
      </form>
    </>
  );
}
