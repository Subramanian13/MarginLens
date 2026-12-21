from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.main import create_app


def test_health_does_not_query_database():
    with TestClient(create_app()) as client, patch.object(Session, "execute") as execute:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    execute.assert_not_called()


def test_readiness_queries_database():
    with TestClient(create_app()) as client, patch.object(Session, "execute") as execute:
        response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert str(execute.call_args.args[0]) == "SELECT 1"


def test_readiness_returns_503_for_database_errors():
    error = OperationalError("SELECT 1", {}, RuntimeError("private database details"))
    with TestClient(create_app()) as client, patch.object(Session, "execute", side_effect=error):
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_unexpected_error_returns_generic_response():
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        with patch.object(Session, "execute", side_effect=RuntimeError("private details")):
            response = client.get("/ready")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
