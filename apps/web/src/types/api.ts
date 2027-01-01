export type InputType =
  | "email"
  | "domain"
  | "username"
  | "nickname"
  | "name"
  | "phone"
  | "image";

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

export interface IdentityAnchor {
  anchor_id: string;
  anchor_type: string;
  value: string;
  normalized_value: string;
  source: "user" | "verified_public_profile" | string;
  source_url?: string | null;
  strength: number;
}

export interface HandleUniqueness {
  score: number;
  band: "low" | "moderate" | "distinctive" | "high" | string;
  length_signal: number;
  character_pattern_signal: number;
  rarity_signal?: number | null;
  collision_signal: number;
  collision_count: number;
  model_version: string;
}

export interface ScoringFactor {
  signal: string;
  weight: number;
  multiplier: number;
  contribution: number;
  evidence_ids: string[];
  source_family?: string | null;
  note?: string | null;
}

export interface IdentityCandidate {
  candidate_id: string;
  seed_id: string;
  candidate_value: string;
  identifier_type: string;
  platform?: string | null;
  profile_url?: string | null;
  generated_by: string;
  transformation_rule?: string | null;
  parent_candidate_id?: string | null;
  pivot_depth: number;
  uniqueness?: HandleUniqueness | null;
  existence_state: string;
  existence_confidence?: number | null;
  attribution_score: number;
  attribution_band: string;
  scoring_factors: ScoringFactor[];
  positive_evidence_ids: string[];
  negative_evidence_ids: string[];
  supporting_signal_families: string[];
  independent_source_families: string[];
  model_version: string;
  requires_review: boolean;
  quarantined: boolean;
  profile_fields: Record<string, unknown>;
  discovered_by_queries: string[];
  source_url?: string | null;
  links: Record<string, unknown>[];
  conflict_reasons: string[];
  existence_evidence_ids: string[];
  attribution_evidence_ids: string[];
  supporting_evidence_count?: number;
  contradicting_evidence_count?: number;
  warning?: string;
}

export interface IdentityQuery {
  query_id: string;
  query_text: string;
  provider?: string | null;
  seed_id: string;
  candidate_id: string;
  template_id: string;
  query_stage: string;
  priority: number;
  anchor_ids: string[];
  template_version: string;
  status: string;
  result_count: number;
  error_code?: string | null;
  provider_results: Record<string, unknown>[];
}

export interface ProviderStatusRecord {
  kind: string;
  name: string;
  status: string;
  message?: string | null;
  http_status?: number | null;
  cache_hit: boolean;
  retries: number;
  calls: number;
  successes: number;
  failures: number;
  cache_hits: number;
}

export interface IdentityPivot {
  pivot_id: string;
  value: string;
  pivot_type: string;
  source_candidate_id: string;
  evidence_id: string;
  depth: number;
  attribution_score: number;
  status: string;
  rejection_reason?: string | null;
  source_url?: string | null;
  excerpt?: string | null;
  priority: number;
}

export interface IdentityPayload {
  module: string;
  input_type: string;
  input_value: string;
  seeds: Array<Record<string, unknown>>;
  anchors: IdentityAnchor[];
  uniqueness: Record<string, HandleUniqueness>;
  candidates: IdentityCandidate[];
  queries: IdentityQuery[];
  search_hits: Array<Record<string, unknown>>;
  provider_statuses: ProviderStatusRecord[];
  pivots: IdentityPivot[];
  pivot_rejections: Array<Record<string, unknown>>;
  warnings: string[];
  search_mode: string;
  ambiguity: string;
  stage_states: Array<Record<string, unknown>>;
  partial: boolean;
  counts: Record<string, number>;
  model_versions: Record<string, unknown>;
  notes: string[];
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
    identity_candidates?: number;
    identity_quarantined?: number;
    identity_provider_failures?: number;
  };
  identity?: IdentityPayload;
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
  metadata?: Record<string, unknown> & {
    identity_evidence?: boolean;
    relationship_state?: string;
    certainty_label?: string;
    attribution_score?: number;
    attribution_band?: string;
    quarantined?: boolean;
    requires_review?: boolean;
    conflict_reasons?: string[];
    not_proof_of_identity?: boolean;
  };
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
  identity?: IdentityPayload;
  candidates?: IdentityCandidate[];
  queries?: IdentityQuery[];
  provider_statuses?: ProviderStatusRecord[];
  pivots?: IdentityPivot[];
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
