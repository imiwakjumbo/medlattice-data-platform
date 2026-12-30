"""Review, publication and audit endpoint contract tests (FR-12, FR-17, FR-26, FR-27, FR-28)."""
from __future__ import annotations

import pytest

from app import db
from tests.conftest import as_role, upload, users  # noqa: F401


@pytest.fixture
def engineer(client, users):
    return as_role(client, "data_engineer")


def import_run(client, headers, name="csv/fixture_seeded_defects.csv") -> str:
    return upload(client, headers, name).json()["run"]["id"]


def review_items(client, run_id, headers):
    return client.get(f"/api/v1/imports/{run_id}/findings", headers=headers, params={"disposition": "review_required"}).json()["items"]


def test_decision_requires_reason_version_and_reviewable_record(client, engineer):
    run_id = import_run(client, engineer)
    item = review_items(client, run_id, engineer)[0]
    url = f"/api/v1/findings/{item['id']}/decisions"
    assert client.post(url, headers=engineer, json={"decision": "accept", "reason": "ok", "expected_version": 0}).status_code == 400
    assert client.post(url, headers=engineer, json={"decision": "maybe", "reason": "long enough", "expected_version": 0}).status_code == 400
    assert client.post(url, headers=engineer, json={"decision": "accept", "reason": "long enough", "expected_version": 7}).status_code == 409
    assert client.post(url, headers=engineer, json={"decision": "accept", "reason": "Reviewed carefully", "expected_version": 0}).status_code == 201
    replay = client.post(url, headers=engineer, json={"decision": "reject", "reason": "Changed my mind", "expected_version": 1})
    assert replay.status_code == 409 and replay.json()["error"]["code"] == "REVIEW_CONFLICT"
    quarantined = client.get(f"/api/v1/imports/{run_id}/findings", headers=engineer, params={"disposition": "quarantined"}).json()["items"][0]
    blocked = client.post(f"/api/v1/findings/{quarantined['id']}/decisions", headers=engineer,
                          json={"decision": "accept", "reason": "Try to force it", "expected_version": 0})
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "INVALID_STATE_TRANSITION"
    assert client.post("/api/v1/findings/00000000-0000-0000-0000-000000000000/decisions", headers=engineer,
                       json={"decision": "accept", "reason": "nothing here", "expected_version": 0}).status_code == 404


def test_role_rules_for_decisions(client, engineer, users):
    run_id = import_run(client, engineer)
    item = review_items(client, run_id, engineer)[0]
    body = {"decision": "accept", "reason": "Reviewer approved", "expected_version": 0}
    assert client.post(f"/api/v1/findings/{item['id']}/decisions", headers=as_role(client, "analyst"), json=body).status_code == 403
    assert client.post(f"/api/v1/findings/{item['id']}/decisions", headers=as_role(client, "reviewer_admin"), json=body).status_code == 201
    assert client.post(f"/api/v1/findings/{item['id']}/decisions", json=body).status_code == 401


def test_publish_transition_rules(client, engineer, users):
    ready = import_run(client, engineer, "csv/fixture_clean.csv")
    assert client.post(f"/api/v1/imports/{ready}/publish", headers=as_role(client, "reviewer_admin")).status_code == 403
    first = client.post(f"/api/v1/imports/{ready}/publish", headers=engineer)
    assert first.status_code == 201 and first.json()["resource_counts"]["Patient"] == 20
    again = client.post(f"/api/v1/imports/{ready}/publish", headers=engineer)
    assert again.status_code == 409 and again.json()["error"]["code"] == "INVALID_STATE_TRANSITION"
    assert again.json()["error"]["details"][0]["current"] == "published"
    pending = import_run(client, engineer)
    response = client.post(f"/api/v1/imports/{pending}/publish", headers=engineer)
    assert response.status_code == 409 and response.json()["error"]["code"] == "REVIEW_PENDING"
    assert response.json()["error"]["details"][0]["pending"] == 1
    failed = upload(client, engineer, "csv/fixture_bad_schema.csv").json()["error"]["run_id"]
    assert client.post(f"/api/v1/imports/{failed}/publish", headers=engineer).status_code == 409
    empty = import_run(client, engineer, "csv/fixture_empty.csv")
    response = client.post(f"/api/v1/imports/{empty}/publish", headers=engineer)
    assert response.status_code == 409 and response.json()["error"]["code"] == "NOTHING_TO_PUBLISH"
    assert client.post("/api/v1/imports/00000000-0000-0000-0000-000000000000/publish", headers=engineer).status_code == 404
    with db.connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM published_snapshot").fetchone()["n"] == 1


def test_analyst_sees_published_run_after_publication(client, engineer, users):
    run_id = import_run(client, engineer, "csv/fixture_clean.csv")
    analyst = as_role(client, "analyst")
    assert client.get(f"/api/v1/imports/{run_id}", headers=analyst).status_code == 404
    client.post(f"/api/v1/imports/{run_id}/publish", headers=engineer)
    assert client.get(f"/api/v1/imports/{run_id}", headers=analyst).status_code == 200
    assert client.get("/api/v1/imports", headers=analyst).json()["count"] == 1
    assert client.get(f"/api/v1/imports/{run_id}/findings", headers=analyst).status_code == 403


def test_audit_access_rules(client, engineer, users):
    import_run(client, engineer)
    reviewer = client.get("/api/v1/audit-events", headers=as_role(client, "reviewer_admin")).json()
    assert reviewer["scope"] == "all" and any(e["action"] == "run.created" for e in reviewer["items"])
    own = client.get("/api/v1/audit-events", headers=engineer).json()
    assert own["scope"] == "own" and all(e["actor"]["username"] == "demo_engineer" for e in own["items"])
    denied = client.get("/api/v1/audit-events", headers=as_role(client, "analyst"))
    assert denied.status_code == 403
    assert client.get("/api/v1/audit-events").status_code == 401
    assert client.post("/api/v1/audit-events", headers=as_role(client, "reviewer_admin"), json={}).status_code == 405
    filtered = client.get("/api/v1/audit-events", headers=engineer, params={"action": "run.processed"}).json()
    assert all(e["action"] == "run.processed" for e in filtered["items"]) and filtered["items"]
    page = client.get("/api/v1/audit-events", headers=engineer, params={"limit": 2}).json()
    assert page["count"] == 2 and page["next_cursor"]
    following = client.get("/api/v1/audit-events", headers=engineer, params={"limit": 2, "cursor": page["next_cursor"]}).json()
    assert {e["id"] for e in page["items"]}.isdisjoint({e["id"] for e in following["items"]})
