# ADR-010 — FHIR R4 subset scope and bounded validation

**Status:** Interpreted

## Scope

The platform maps **synthetic** data to exactly three FHIR R4 (4.0.1) resource types:

| Resource | Elements populated |
|---|---|
| `Patient` | `id`, `meta`, `identifier` (synthetic namespace), `name` (`Synthetic Person NNN`), `gender` |
| `Observation` | `id`, `meta`, `status`, `code`, `subject`, `effectiveDateTime`, `issued`, `valueQuantity` or `dataAbsentReason` |
| `DiagnosticReport` | `id`, `meta`, `status`, `code`, `subject`, `effectiveDateTime`, `issued`, `result` |

`Bundle` of type `collection` is used only as a read-only paged export container.

## Validation boundary

Resources are validated by the application's own **bounded structural validator** built on Pydantic models
(`app/fhir/validator.py`). It checks, for the subset above:

- `resourceType` is one of the three supported types;
- required elements are present with the correct primitive types and FHIR JSON representation;
- every reference (`subject`, `result`) is a local reference that resolves to a resource **in the same
  snapshot** and, for `DiagnosticReport.result`, to an observation of the same patient;
- code systems are the documented synthetic or UCUM system URIs.

## Explicit non-claims

This is **not** a FHIR validator, terminology service, FHIR server or conformance claim. The validator
does not check cardinalities beyond the subset, invariants, profiles, terminology bindings, extensions or
search parameters. No `CapabilityStatement` is published. SMART on FHIR, HL7 v2 and DHIS2 exchange are
out of scope.
