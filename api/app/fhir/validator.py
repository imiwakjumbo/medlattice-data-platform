"""Bounded structural validator for the FHIR R4 subset (FR-16, ADR-010).

This is NOT a FHIR validator: it checks required elements, primitive types and local
reference integrity for Patient/Observation/DiagnosticReport only. No profiles,
invariants, terminology bindings or search parameters are evaluated.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

LOCAL_REFERENCE = re.compile(r"^(Patient|Observation|DiagnosticReport)/[A-Za-z][A-Za-z0-9\-\.]{0,63}$")
ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9\-\.]{0,63}$")
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?)?$")


class Coding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    system: str
    code: str
    display: str | None = None


class Identifier(BaseModel):
    model_config = ConfigDict(extra="forbid")
    system: str
    value: str


class HumanName(BaseModel):
    model_config = ConfigDict(extra="forbid")
    use: Literal["official"] | None = None
    text: str


class Meta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    versionId: str
    lastUpdated: str = Field(pattern=TIMESTAMP)
    tag: list[Coding]


class CodeableConcept(BaseModel):
    model_config = ConfigDict(extra="forbid")
    coding: list[Coding] = Field(min_length=1)
    text: str | None = None


class Reference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str = Field(pattern=LOCAL_REFERENCE)


class Quantity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float = Field(gt=0)
    unit: str
    system: str
    code: str


class PatientResource(BaseModel):
    resourceType: Literal["Patient"]
    id: str = Field(pattern=ID_PATTERN)
    meta: Meta
    identifier: list[Identifier] = Field(min_length=1)
    name: list[HumanName] = Field(min_length=1)
    gender: Literal["male", "female", "other", "unknown"]


class ObservationResource(BaseModel):
    resourceType: Literal["Observation"]
    id: str = Field(pattern=ID_PATTERN)
    meta: Meta
    status: Literal["registered", "preliminary", "final", "amended", "corrected", "cancelled", "entered-in-error", "unknown"]
    code: CodeableConcept
    subject: Reference
    effectiveDateTime: str = Field(pattern=TIMESTAMP)
    issued: str = Field(pattern=TIMESTAMP)
    valueQuantity: Quantity | None = None
    dataAbsentReason: CodeableConcept | None = None

    @model_validator(mode="after")
    def exactly_one_value(self) -> "ObservationResource":
        if bool(self.valueQuantity) == bool(self.dataAbsentReason):
            raise ValueError("exactly one of valueQuantity or dataAbsentReason is required")
        if self.subject.reference.split("/")[0] != "Patient":
            raise ValueError("Observation.subject must reference a Patient")
        return self


class DiagnosticReportResource(BaseModel):
    resourceType: Literal["DiagnosticReport"]
    id: str = Field(pattern=ID_PATTERN)
    meta: Meta
    status: Literal["final"]
    code: CodeableConcept
    subject: Reference
    effectiveDateTime: str = Field(pattern=TIMESTAMP)
    issued: str = Field(pattern=TIMESTAMP)
    result: list[Reference] = Field(min_length=1)

    @model_validator(mode="after")
    def references_are_observations(self) -> "DiagnosticReportResource":
        if self.subject.reference.split("/")[0] != "Patient":
            raise ValueError("DiagnosticReport.subject must reference a Patient")
        for ref in self.result:
            if ref.reference.split("/")[0] != "Observation":
                raise ValueError("DiagnosticReport.result must reference Observations")
        return self


MODELS = {"Patient": PatientResource, "Observation": ObservationResource, "DiagnosticReport": DiagnosticReportResource}


class FhirSubsetError(ValueError):
    pass


def validate_resource(resource: dict) -> PatientResource | ObservationResource | DiagnosticReportResource:
    model = MODELS.get(resource.get("resourceType", ""))
    if model is None:
        raise FhirSubsetError(f"Unsupported resourceType {resource.get('resourceType')!r}")
    try:
        return model.model_validate(resource)
    except ValidationError as exc:
        paths = [".".join(str(p) for p in e["loc"]) for e in exc.errors()]
        raise FhirSubsetError(f"{resource.get('resourceType')} failed subset validation: {paths}") from exc


def validate_bundle(resources: list[dict]) -> None:
    """Structural validation plus local reference integrity within the set."""
    ids = set()
    for resource in resources:
        validate_resource(resource)
        key = (resource["resourceType"], resource["id"])
        if key in ids:
            raise FhirSubsetError(f"Duplicate resource {key}")
        ids.add(key)
    by_ref = {f"{r['resourceType']}/{r['id']}": r for r in resources}
    for resource in resources:
        refs = []
        if resource["resourceType"] == "Observation":
            refs = [resource["subject"]["reference"]]
        elif resource["resourceType"] == "DiagnosticReport":
            refs = [resource["subject"]["reference"]] + [r["reference"] for r in resource["result"]]
        for ref in refs:
            if ref not in by_ref:
                raise FhirSubsetError(f"Unresolved local reference {ref}")
        if resource["resourceType"] == "DiagnosticReport":
            for ref in resource["result"]:
                if by_ref[ref["reference"]]["subject"]["reference"] != resource["subject"]["reference"]:
                    raise FhirSubsetError("DiagnosticReport links an observation of a different patient")
