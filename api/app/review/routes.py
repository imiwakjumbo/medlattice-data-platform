"""Review decision and publication endpoints (FR-12, W02)."""
from __future__ import annotations

import psycopg
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.auth.dependencies import get_conn, require
from app.auth.sessions import Actor
from app.review import service


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str = Field(pattern=r"^(accept|reject)$")
    reason: str = Field(min_length=3, max_length=500)
    expected_version: int = Field(ge=0)


class DecisionResponse(BaseModel):
    finding_id: str
    raw_record_id: str
    decision: str
    reason: str
    disposition: str
    review_version: int
    actor: dict


class Snapshot(BaseModel):
    id: str
    run_id: str
    version: int
    rule_version: str
    output_hash: str
    resource_counts: dict
    published_at: str
    published_by: dict
    links: dict


router = APIRouter(tags=["review"])


@router.post("/findings/{finding_id}/decisions", response_model=DecisionResponse, status_code=201,
             summary="Accept or reject an ambiguous record with a justification (engineer or reviewer)")
def decide(
    finding_id: str,
    body: DecisionRequest,
    actor: Actor = Depends(require("review:decide")),
    conn: psycopg.Connection = Depends(get_conn),
) -> DecisionResponse:
    return DecisionResponse(**service.decide(conn, actor, finding_id, decision=body.decision, reason=body.reason,
                                             expected_version=body.expected_version))


@router.post("/imports/{run_id}/publish", response_model=Snapshot, status_code=201,
             summary="Publish the accepted set of a ready run atomically (data_engineer)")
def publish(
    run_id: str,
    actor: Actor = Depends(require("run:publish")),
    conn: psycopg.Connection = Depends(get_conn),
) -> Snapshot:
    return Snapshot(**service.publish(conn, actor, run_id))
