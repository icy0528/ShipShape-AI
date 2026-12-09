import type {
  AgentRun,
  AIStatus,
  AnalyzerRun,
  Approval,
  Finding,
  PatchRecord,
  RemediationPlan,
  ScanStatus,
  Severity,
  Verification,
} from './scan'

export type BlueprintStatus = 'recommended' | 'conditional' | 'not_needed'
export type BlueprintPriority = 'high' | 'medium' | 'low'

export interface BlueprintMiddleware {
  key: string
  name: string
  category: string
  status: BlueprintStatus
  rationale: string
  conditions: string[]
  alternatives: string[]
  cost: string
  priority: BlueprintPriority
  evidence: string[]
}

export interface BlueprintLayer {
  name: string
  responsibility: string
  current_state: string
  target_state: string
  actions: string[]
}

export interface BlueprintStep {
  order: number
  title: string
  description: string
  depends_on: string[]
  acceptance_criteria: string[]
}

export interface ArchitectureBlueprint {
  id: string
  scan_id: string
  version: number
  title: string
  summary: string
  generator: string
  created_at: string
  current_state: string[]
  target_state: string[]
  principles: string[]
  layers: BlueprintLayer[]
  middleware: BlueprintMiddleware[]
  steps: BlueprintStep[]
  acceptance_criteria: string[]
  risks: string[]
  limitations: string[]
}

export interface ReportProject {
  id: string
  name: string
  primary_language: string | null
  top_technologies: string[]
  file_count: number
  total_bytes: number
}

export interface ReportScan {
  id: string
  status: ScanStatus
  current_stage: string
  progress: number
  ai_status: AIStatus
  ai_error: string | null
  error_summary: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  total_findings: number
  severity_counts: Record<string, number>
}

export interface ReportScope {
  tools: string[]
  languages: string[]
  frameworks: string[]
  analysis_modes: string[]
  limitations: string[]
}

export interface DiffFinding {
  rule_id: string
  title: string
  severity: Severity
  category: string
  file_path: string | null
  line_start: number | null
  source_tool: string
  status: string
}

export interface RiskDiff {
  previous_scan_id: string | null
  previous_scan_created_at: string | null
  new_findings: DiffFinding[]
  fixed_findings: DiffFinding[]
  no_longer_detected: DiffFinding[]
  still_open: DiffFinding[]
  severity_delta: Record<string, number>
  note: string
}

export interface RemainingRisk {
  severity: Severity
  title: string
  reason: string
  location: string | null
}

export interface UnverifiedItem {
  area: string
  detail: string
  impact: string
}

export interface ReportData {
  generated_at: string
  project: ReportProject
  scan: ReportScan
  scope: ReportScope
  analyzer_runs: AnalyzerRun[]
  agent_runs: AgentRun[]
  findings: Finding[]
  severity_counts: Record<string, number>
  category_counts: Record<string, number>
  approvals: Approval[]
  patches: PatchRecord[]
  verification: Verification[]
  remediation_plan: RemediationPlan | null
  blueprint: ArchitectureBlueprint | null
  diff: RiskDiff | null
  remaining_risks: RemainingRisk[]
  unverified: UnverifiedItem[]
  limitations: string[]
  conclusion: string
}
