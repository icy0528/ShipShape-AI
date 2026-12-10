export interface EvaluationMetrics {
  precision: number | null
  recall: number | null
  f1: number | null
  accuracy: number | null
}

export interface RuleEvaluation extends EvaluationMetrics {
  rule_id: string
  title: string
  category: string
  expected: number
  detected: number
  true_positives: number
  false_positives: number
  false_negatives: number
}

export interface CategoryEvaluation extends EvaluationMetrics {
  category: string
  expected: number
  detected: number
  true_positives: number
  false_positives: number
  false_negatives: number
}

export interface ExpectedRuleRef {
  rule_id: string
  file_path: string | null
}

export interface SampleEvaluation extends EvaluationMetrics {
  id: string
  role: string
  status: string
  expected: number
  detected: number
  true_positives: number
  false_positives: ExpectedRuleRef[]
  false_negatives: ExpectedRuleRef[]
  duration_ms: number
  error: string | null
}

export interface StructureEvaluation extends EvaluationMetrics {
  dataset: string
  version: number
  description: string
  generated_at: string
  duration_ms: number
  samples: number
  total_expected: number
  total_detected: number
  true_positives: number
  false_positives: number
  false_negatives: number
  rules: RuleEvaluation[]
  categories: CategoryEvaluation[]
  sample_results: SampleEvaluation[]
  limitations: string[]
}
