#!/usr/bin/env python3
"""Create or refresh the three local demo identities.

Run from the ``api`` directory:  python scripts/bootstrap_demo.py
Passwords come from DEMO_ENGINEER_PASSWORD, DEMO_ANALYST_PASSWORD and
DEMO_REVIEWER_PASSWORD (see .env.example). There are no default passwords;
the script refuses to run when a value is missing or shorter than 12 characters.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db  # noqa: E402
from app.auth.passwords import hash_password  # noqa: E402
from app.config import get_settings  # noqa: E402

DEMO_USERS = (
    ("demo_engineer", "data_engineer", "Demo Data Engineer", "DEMO_ENGINEER_PASSWORD"),
    ("demo_analyst", "analyst", "Demo Health Data Analyst", "DEMO_ANALYST_PASSWORD"),
    ("demo_reviewer", "reviewer_admin", "Demo Technical Reviewer", "DEMO_REVIEWER_PASSWORD"),
)


def bootstrap(settings=None) -> list[str]:
    settings = settings or get_settings()
    created: list[str] = []
    db.open_pool(settings.database_url)
    try:
        with db.transaction() as conn:
            for username, role, display_name, env_name in DEMO_USERS:
                password = settings.demo_passwords.get(role) or ""
                if len(password) < 12:
                    raise SystemExit(
                        f"{env_name} must be set to a value of at least 12 characters; "
                        "no default passwords exist"
                    )
                pw_hash = hash_password(password)
                conn.execute(
                    """
                    INSERT INTO app_user (username, role, display_name, password_hash)
                    VALUES (%s, %s::user_role, %s, %s)
                    ON CONFLICT (username) DO UPDATE
                       SET password_hash = EXCLUDED.password_hash,
                           role          = EXCLUDED.role,
                           display_name  = EXCLUDED.display_name
                    """,
                    (username, role, display_name, pw_hash),
                )
                created.append(username)
    finally:
        db.close_pool()
    return created


if __name__ == "__main__":
    users = bootstrap()
    print("Demo identities ready:", ", ".join(users))
