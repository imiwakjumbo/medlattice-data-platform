from app import __version__


def test_health_is_public_and_sanitized(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body == {"status": "ok", "service": "medlattice-api", "version": __version__}
    # No configuration, user or dataset content leaks through the probe.
    for secret in ("password", "database", "token", "postgres"):
        assert secret not in response.text.lower()


def test_request_id_is_echoed(client):
    response = client.get("/api/v1/health", headers={"X-Request-ID": "trace-12345678"})
    assert response.headers["X-Request-ID"] == "trace-12345678"


def test_unknown_route_uses_error_envelope(client):
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert "request_id" in response.json()["error"]
