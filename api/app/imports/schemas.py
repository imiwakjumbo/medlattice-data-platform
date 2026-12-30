"""Pydantic response models for imports and findings (documented in the OpenAPI document)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Totals(BaseModel):
    raw: int = 0
    valid: int = 0
    quarantined: int = 0
    review_required: int = 0
    accepted_after_review: int = 0
    rejected_after_review: int = 0
    exact_duplicates: int = 0
    unique_rows: int = 0
    observations: int = 0
    reports: int = 0
    blocking_findings: int = 0
    review_findings: int = 0
    info_findings: int = 0
    dataset_blocking_findings: int = 0


class ImportRun(BaseModel):
    id: str
    status: str
    label: str
    format: str
    schema_version: str
    rule_version: str
    checksum_sha256: str
    byte_size: int
    original_filename: str
    started_at: str
    finished_at: str | None = None
    failure_code: str | None = None
    totals: Totals
    snapshot_id: str | None = None
    created_by: dict | None = None
    links: dict = Field(default_factory=dict)


class ImportCreated(BaseModel):
    run: ImportRun
    idempotent_replay: bool = False


class Finding(BaseModel):
    id: str
    run_id: str
    row_number: int | None = None
    record_type: str | None = None
    rule_id: str
    rule_version: str
    severity: str
    field_path: str
    message: str
    details: dict = Field(default_factory=dict)
    disposition: str | None = None
    review_version: int | None = None
    source: dict | None = None
    normalized: dict | None = None
    decision: dict | None = None


class FindingsPage(BaseModel):
    items: list[Finding]
    next_cursor: str | None = None
    count: int
    rule_counts: dict[str, dict[str, int]] = Field(default_factory=dict)


class RunsPage(BaseModel):
    items: list[ImportRun]
    next_cursor: str | None = None
    count: int
