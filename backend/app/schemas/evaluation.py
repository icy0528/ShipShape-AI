"""Schemas for the deterministic rule evaluation report."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class EvaluationMetrics(BaseModel):
    precision: float | None = None
    recall: float | None = None
    f1: float | None = None
    accuracy: float | None = None


class RuleEvaluationData(EvaluationMetrics):
    rule_id: str
    title: str
    category: str
    expected: int = 0
    detected: int = 0
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0


class CategoryEvaluationData(EvaluationMetrics):
    category: str
    expected: int = 0
    detected: int = 0
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0


class ExpectedRuleRef(BaseModel):
    rule_id: str
    file_path: str | None = None


class SampleEvaluationData(EvaluationMetrics):
    id: str
    role: str
    status: str
    expected: int = 0
    detected: int = 0
    true_positives: int = 0
    false_positives: list[ExpectedRuleRef] = Field(default_factory=list)
    false_negatives: list[ExpectedRuleRef] = Field(default_factory=list)
    duration_ms: int = 0
    error: str | None = None


class StructureEvaluationData(EvaluationMetrics):
    dataset: str
    version: int
    description: str
    generated_at: datetime
    duration_ms: int
    samples: int = 0
    total_expected: int = 0
    total_detected: int = 0
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    rules: list[RuleEvaluationData] = Field(default_factory=list)
    categories: list[CategoryEvaluationData] = Field(default_factory=list)
    sample_results: list[SampleEvaluationData] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
