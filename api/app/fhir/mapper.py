"""Bounded FHIR R4 (4.0.1) mapping for the synthetic subset (ADR-010).

Only Patient, Observation and DiagnosticReport are produced. Resource IDs are derived
deterministically from logical keys so identical input yields identical output (FR-18).
"""
from __future__ import annotations

from app.common.canonical import sha256_hex
from app.validation.lab_catalog import SYNTHETIC_CODE_SYSTEM, SYNTHETIC_PATIENT_SYSTEM, UCUM_SYSTEM

FHIR_VERSION = "4.0.1"
META_SYSTEM = "http://medlattice.example/fhir/meta"
DATA_ABSENT_SYSTEM = "http://terminology.hl7.org/CodeSystem/data-absent-reason"
REPORT_CODE_SYSTEM = "http://medlattice.example/fhir/synthetic-report-codes"
OBSERVATION_STATUSES = frozenset({"registered", "preliminary", "final", "amended", "corrected", "cancelled", "entered-in-error", "unknown"})


def resource_id(kind: str, *key_parts: str) -> str:
    return f"{kind.lower()}-{sha256_hex('|'.join(key_parts))[:24]}"


def _meta(snapshot_id: str, published_at: str) -> dict:
    return {
        "versionId": snapshot_id,
        "lastUpdated": published_at,
        "tag": [{"system": META_SYSTEM, "code": "synthetic", "display": "Synthetic demonstration data"}],
    }


def patient_resource(key: str, display_name: str, gender: str, snapshot_id: str, published_at: str) -> dict:
    return {
        "resourceType": "Patient",
        "id": resource_id("Patient", key),
        "meta": _meta(snapshot_id, published_at),
        "identifier": [{"system": SYNTHETIC_PATIENT_SYSTEM, "value": key}],
        "name": [{"use": "official", "text": display_name}],
        "gender": gender if gender in ("male", "female", "other") else "unknown",
    }


def observation_resource(normalized: dict, patient_key: str, snapshot_id: str, published_at: str) -> dict:
    status = normalized.get("result_status") or "final"
    resource = {
        "resourceType": "Observation",
        "id": resource_id("Observation", patient_key, normalized["observation_id"]),
        "meta": _meta(snapshot_id, published_at),
        "status": status if status in OBSERVATION_STATUSES else "unknown",
        "code": {
            "coding": [
                {
                    "system": SYNTHETIC_CODE_SYSTEM,
                    "code": normalized["test_code"],
                    "display": normalized.get("test_display") or normalized["test_code"],
                }
            ],
            "text": normalized.get("test_display") or normalized["test_code"],
        },
        "subject": {"reference": f"Patient/{resource_id('Patient', patient_key)}"},
        "effectiveDateTime": normalized["observed_at"],
        "issued": normalized["recorded_at"],
    }
    if normalized.get("value") is not None:
        unit = normalized.get("unit") or ""
        resource["valueQuantity"] = {
            "value": float(normalized["value"]),
            "unit": unit,
            "system": UCUM_SYSTEM,
            "code": unit,
        }
    else:
        reason = normalized.get("data_absent_reason") or "unknown"
        resource["dataAbsentReason"] = {"coding": [{"system": DATA_ABSENT_SYSTEM, "code": reason}]}
    return resource


def report_resource(
    report_key: str, patient_key: str, effective_at: str, issued_at: str,
    observation_refs: list[str], snapshot_id: str, published_at: str,
) -> dict:
    return {
        "resourceType": "DiagnosticReport",
        "id": resource_id("DiagnosticReport", report_key),
        "meta": _meta(snapshot_id, published_at),
        "status": "final",
        "code": {
            "coding": [{"system": REPORT_CODE_SYSTEM, "code": "synthetic-panel", "display": "Synthetic laboratory panel"}],
            "text": "Synthetic laboratory panel",
        },
        "subject": {"reference": f"Patient/{resource_id('Patient', patient_key)}"},
        "effectiveDateTime": effective_at,
        "issued": issued_at,
        "result": [{"reference": f"Observation/{ref}"} for ref in observation_refs],
    }
