"""Synthetic laboratory catalog and vocabulary for rule version dq-rules/1.0 (ADR-007).

These are demonstration codes, not LOINC or any clinical terminology. Units are
matched exactly (case-sensitive, as in UCUM) and never converted.
"""
from __future__ import annotations

import re

RULE_VERSION = "dq-rules/1.0"
SUPPORTED_SCHEMA_VERSIONS = frozenset({"medlattice-lab/1.0"})

SYNTHETIC_CODE_SYSTEM = "http://medlattice.example/fhir/synthetic-lab-codes"
SYNTHETIC_PATIENT_SYSTEM = "http://medlattice.example/fhir/synthetic-patient-keys"
UCUM_SYSTEM = "http://unitsofmeasure.org"

LAB_TESTS: dict[str, dict] = {
    "HGB": {"display": "Haemoglobin", "units": ("g/dL", "g/L")},
    "GLU": {"display": "Glucose", "units": ("mg/dL", "mmol/L")},
    "WBC": {"display": "White blood cell count", "units": ("10^9/L", "10*9/L", "/uL")},
    "CREA": {"display": "Creatinine", "units": ("mg/dL", "umol/L")},
}

RESULT_STATUSES = frozenset({"final", "preliminary", "corrected", "entered-in-error"})
DATA_ABSENT_REASONS = frozenset({"unknown", "not-performed", "not-applicable", "specimen-error"})

# Synthetic identifiers: SYN-P followed by three to six digits.
SYNTHETIC_KEY_RE = re.compile(r"^SYN-P\d{3,6}$")
# Plausible real identifiers that must never appear in fixture material.
IDENTIFIER_LIKE_RE = re.compile(r"\b\d{10}\b")
EMAIL_LIKE_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)
SYNTHETIC_NAME_RE = re.compile(r"^Synthetic Person \d{3,6}$")

CSV_REQUIRED_COLUMNS = (
    "synthetic_patient_key",
    "observation_id",
    "test_code",
    "value",
    "unit",
    "observed_at",
    "recorded_at",
)
CSV_OPTIONAL_COLUMNS = (
    "result_status",
    "data_absent_reason",
    "report_id",
    "report_effective_date",
)
CSV_KNOWN_COLUMNS = CSV_REQUIRED_COLUMNS + CSV_OPTIONAL_COLUMNS
