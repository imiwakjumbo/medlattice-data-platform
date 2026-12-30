"""Role-based permission matrix (Stage 02) evaluated on the server only (ADR-001)."""
from __future__ import annotations

ROLES = ("data_engineer", "analyst", "reviewer_admin")

PERMISSIONS: dict[str, frozenset[str]] = {
    "import:create": frozenset({"data_engineer"}),
    "runs:read:any": frozenset({"data_engineer", "reviewer_admin"}),
    "findings:read": frozenset({"data_engineer", "reviewer_admin"}),
    "review:decide": frozenset({"data_engineer", "reviewer_admin"}),
    "run:publish": frozenset({"data_engineer"}),
    "analytics:read": frozenset(ROLES),
    "fhir:read": frozenset(ROLES),
    "audit:read:any": frozenset({"reviewer_admin"}),
    "audit:read:own": frozenset({"data_engineer"}),
}


def can(role: str, permission: str) -> bool:
    return role in PERMISSIONS.get(permission, frozenset())


def permissions_for(role: str) -> list[str]:
    return sorted(name for name, roles in PERMISSIONS.items() if role in roles)
