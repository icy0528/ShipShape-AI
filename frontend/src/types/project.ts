export type Confidence = 'high' | 'medium' | 'low'
export type TechnologyCategory =
  | 'language'
  | 'framework'
  | 'package_manager'
  | 'database'
  | 'cache'
  | 'deployment'

export interface StackEvidence {
  rule_id: string
  path: string
  detail: string
}

export interface DetectedTechnology {
  key: string
  name: string
  category: TechnologyCategory
  confidence: Confidence
  confidence_reason: string
  evidence: StackEvidence[]
}

export interface FileStats {
  total_files: number
  total_directories: number
  total_bytes: number
  by_extension: Record<string, number>
}

export interface ProjectProfile {
  primary_language: string | null
  languages: DetectedTechnology[]
  frameworks: DetectedTechnology[]
  package_managers: DetectedTechnology[]
  databases: DetectedTechnology[]
  caches: DetectedTechnology[]
  deployment: DetectedTechnology[]
  deep_analysis_supported: boolean
  supported_analyzers: string[]
  capability_limitations: string[]
  file_stats: FileStats
}

import type { ScanSummary } from './scan'

export interface ProjectSummary {
  id: string
  name: string
  description: string | null
  status: string
  primary_language: string | null
  top_technologies: string[]
  file_count: number
  total_bytes: number
  created_at: string
  updated_at: string
  latest_scan: ScanSummary | null
}

export interface ProjectDetail extends ProjectSummary {
  source_type: string
  profile: ProjectProfile
}

export interface ProjectListData {
  items: ProjectSummary[]
  total: number
  limit: number
  offset: number
}
