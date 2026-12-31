export type InputType = "email" | "domain" | "username" | "phone" | "image";

export type InvestigationStatus =
  | "pending"
  | "running"
  | "completed"
  | "partial"
  | "failed"
  | "cancelled";

export type ModuleStatus =
  | "pending"
  | "running"
  | "completed"
  | "no_results"
  | "skipped"
  | "rate_limited"
  | "timeout"
  | "unavailable"
  | "failed";

export type InvestigationMode = "quick" | "standard" | "custom" | "refresh";

export interface ModuleInfo {
  name: string;
  description: string;
  category: string;
  supported_input_types: InputType[];
  cost: "low" | "medium" | "high" | string;
  enabled: boolean;
  configured?: boolean;
  health: string;
  demo: boolean;
}

export interface ModuleRun {
  id: number;
  investigation_id: string;
  module: string;
  status: ModuleStatus;
  summary: string | null;
  error_code: string | null;
  duration_ms: number;
  started_at: string | null;
  completed_at: string | null;
}

export interface EvidenceSourceRef {
  source: string;
  source_url: string | null;
  observed_at: string;
}

export interface EvidenceItem {
  value: string;
  evidence_type: string;
  source: string;
  source_url: string | null;
  observed_at: string;
  confidence: number;
  verification_status: string;
  metadata: Record<string, unknown> & {
    confidence_rationale?: string;
    sources?: EvidenceSourceRef[];
    demo?: boolean;
  };
}

export interface ModuleSummary {
  module: string;
  status: ModuleStatus;
  summary: string | null;
  duration_ms: number;
  error_code: string | null;
  evidence_count: number;
}

export interface AggregatedResults {
  investigation_id: string;
  input: { type: InputType; value: string };
  generated_at: string;
  modules: ModuleSummary[];
  findings: EvidenceItem[];
  summary: {
    evidence_count: number;
    module_count: number;
    completed_modules: number;
    failed_modules: number;
    overall_confidence: number;
  };
}

export interface EntityItem {
  id?: number;
  type: string;
  value: string;
  normalized_value: string;
  evidence_count: number;
}

export interface RelationshipItem {
  id?: number;
  subject_type: string;
  subject_value: string;
  subject_normalized: string;
  predicate: string;
  object_type: string;
  object_value: string;
  object_normalized: string;
  evidence_type: string | null;
  source: string | null;
  source_url: string | null;
  confidence: number;
  verification_status: string | null;
  observed_at: string | null;
}

export interface Investigation {
  id: string;
  input_type: InputType;
  value: string;
  mode: InvestigationMode;
  status: InvestigationStatus;
  requested_modules: string[];
  selected_modules: string[];
  options?: Record<string, unknown>;
  error: string | null;
  summary: AggregatedResults["summary"] | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  results?: AggregatedResults | null;
  module_runs?: ModuleRun[];
  evidence_count?: number;
  overall_confidence?: number;
  module_summary?: ModuleSummary[];
}

export interface InvestigationEvent {
  id: number;
  investigation_id: string;
  type: string;
  message: string;
  data: Record<string, unknown>;
  timestamp: string;
}

export interface Report {
  report_version: string;
  generated_at: string;
  investigation: {
    id: string;
    input_type: InputType;
    value: string;
    mode: InvestigationMode;
    status: InvestigationStatus;
    created_at: string;
    completed_at: string | null;
  };
  summary: Partial<AggregatedResults["summary"]>;
  modules: ModuleSummary[];
  findings: EvidenceItem[];
  entities: EntityItem[];
  relationships: RelationshipItem[];
  module_runs: ModuleRun[];
  events: InvestigationEvent[];
}

export interface CreateInvestigationInput {
  input_type: InputType;
  value: string;
  mode: InvestigationMode;
  modules?: string[];
  options?: Record<string, unknown>;
}

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  modules: number;
}
