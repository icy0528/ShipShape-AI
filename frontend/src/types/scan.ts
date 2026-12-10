export type ScanStatus =
  | 'queued'
  | 'running'
  | 'waiting_for_approval'
  | 'blocked'
  | 'completed'
  | 'failed'
export type ApprovalStatus = 'pending' | 'approved' | 'rejected' | 'expired'
export type ApprovalDecision = 'approved' | 'rejected'
export type AnalyzerStatus = 'completed' | 'partial' | 'skipped' | 'failed'
export type AIStatus = 'disabled' | 'completed' | 'partial' | 'failed'
export type AgentMode = 'ai' | 'deterministic' | 'skipped'
export type EvidenceKind = 'deterministic' | 'inferred'
export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'info'
export type FindingCategory =
  | 'security'
  | 'architecture'
  | 'reliability'
  | 'deployment'
  | 'dependency'
  | 'maintainability'
export type FindingStatus =
  | 'open'
  | 'fixed'
  | 'accepted'
  | 'false_positive'
  | 'wont_fix'
export type FindingConfidence = 'high' | 'medium' | 'low'

export interface AnalyzerRun {
  tool_name: string
  status: AnalyzerStatus
  duration_ms: number | null
  finding_count: number
  error_summary: string | null
  limitations: string[]
}

export interface AgentRun {
  agent_name: string
  status: AnalyzerStatus
  mode: AgentMode
  provider: string | null
  model: string | null
  duration_ms: number | null
  summary: string | null
  error_summary: string | null
  finding_count: number
  limitations: string[]
}

export interface PatchProposal {
  file_path: string
  original_sha256: string
  line_start: number
  line_end: number
  replacement: string
  summary: string
}

export interface RemediationAction {
  finding_id: string | null
  title: string
  severity: Severity
  category?: string | null
  source_tool?: string | null
  rule_id?: string | null
  target_files: string[]
  strategy: string
  side_effects: string[]
  required_permission: string
  test_plan: string[]
  rollback_plan: string
  auto_fix_allowed: boolean
  approval_required?: boolean
  patch: PatchProposal | null
}

export interface Approval {
  id: string
  scan_id: string
  plan_id: string
  plan_version: number
  action_index: number
  action_hash: string
  action_title: string
  action_snapshot: Record<string, unknown>
  requested_by: string
  status: ApprovalStatus
  decision: string | null
  decided_by: string | null
  decision_at: string | null
  expires_at: string
  created_at: string
}

export interface PatchRecord {
  id: string
  scan_id: string
  finding_id: string | null
  action_hash: string
  patch_summary: string
  patch_hash: string
  changed_files: string[]
  execution_status: 'applied' | 'failed'
  verification_status: 'pending' | 'verified' | 'failed' | 'skipped'
  created_at: string
}

export interface Verification {
  id: string
  scan_id: string
  patch_id: string
  check_type: string
  command_name: string
  exit_code: number | null
  status: 'passed' | 'failed' | 'skipped'
  sanitized_output: string
  started_at: string | null
  finished_at: string | null
  created_at: string
}

export interface RemediationPlan {
  id: string
  scan_id: string
  version: number
  title: string
  summary: string
  actions: RemediationAction[]
  risk_level: string
  status: string
  generator: string
  created_at: string
}

export interface ScanSummary {
  id: string
  project_id: string
  project_name: string
  status: ScanStatus
  current_stage: string
  progress: number
  created_at: string
  started_at: string | null
  finished_at: string | null
  total_findings: number
  severity_counts: Record<string, number>
  ai_status: AIStatus
}

export interface DependencyProfile {
  status: AnalyzerStatus
  manifests: string[]
  ecosystems: Record<string, number>
  packages: number
  direct_packages: number
  unpinned: number
  vulnerabilities: number
  severity_counts: Record<string, number>
  licenses: Record<string, number>
  deny_licenses: string[]
  advisory_source: string
  advisory_generated_at: string | null
  truncated: boolean
  limitations: string[]
}

export interface ScanDetail extends ScanSummary {
  error_summary: string | null
  ai_error: string | null
  structure_profile: StructureProfile | null
  structure_triage: StructureTriage | null
  dependency_profile: DependencyProfile | null
  analyzer_runs: AnalyzerRun[]
  agent_runs: AgentRun[]
  remediation_plan: RemediationPlan | null
  approvals: Approval[]
  patches: PatchRecord[]
  verification: Verification[]
}

export interface ScanListData {
  items: ScanSummary[]
  total: number
  limit: number
  offset: number
}

export interface Finding {
  id: string
  finding_id: string
  scan_id: string
  category: FindingCategory
  severity: Severity
  title: string
  description: string
  file_path: string | null
  line_start: number | null
  line_end: number | null
  evidence: string | null
  confidence: FindingConfidence
  impact: string
  recommended_action: string
  auto_fix_allowed: boolean
  source_tool: string
  source_agent: string | null
  evidence_kind: EvidenceKind
  rule_id: string
  status: FindingStatus
  details: Record<string, unknown>
  created_at: string
}

export interface FindingsData {
  items: Finding[]
  total: number
  limit: number
  offset: number
  severity_counts: Record<string, number>
  category_counts: Record<string, number>
}

export interface FindingFilters {
  severity: Severity | 'all'
  category: FindingCategory | 'all'
  status: FindingStatus | 'all'
}

export interface ScannerTool {
  name: string
  status: 'available' | 'unavailable'
  version: string | null
  detail: string
  supported_languages: string[]
  limitations: string[]
}

export interface ScannerToolsData {
  tools: ScannerTool[]
}

export interface StructureRuleSummary {
  rule_id: string
  title: string
  category: string
  severity: string
  confidence: string
}

export interface StructureProfile {
  status: AnalyzerStatus | 'not_run'
  languages: string[]
  files_scanned: number
  modules: number
  dependencies: number
  layers: Record<string, number>
  duplicate_clusters: number
  dead_code_candidates: number
  truncated: boolean
  inferred: boolean
  config_source?: string
  config_version?: number
  config_confirmed?: boolean
  rules: StructureRuleSummary[]
  limitations: string[]
}

export type TriageStatus = 'not_run' | 'completed' | 'skipped' | 'failed'

export interface StructureTriageItem {
  finding_ref: string
  title: string
  severity: string
  rule_id: string
  file_path: string | null
  line_start: number | null
  is_actionable: boolean
  confidence: 'high' | 'medium' | 'low'
  evidence_refs: string[]
  suggestion: string
  reason: string
  manual_review_required: boolean
}

export interface StructureTriage {
  status: TriageStatus
  provider: string | null
  model: string | null
  duration_ms: number | null
  summary: string
  items: StructureTriageItem[]
  limitations: string[]
  stats: Record<string, number>
  error_summary: string | null
  generated_at: string | null
}
