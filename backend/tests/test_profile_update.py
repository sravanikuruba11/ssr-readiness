"""
Tests for PATCH /api/v1/auth/profile

Verifies:
  - Authenticated user can update their full_name and institution_name.
  - Updated values are persisted to the database.
  - Blank / whitespace-only values are rejected with 422.
  - Unauthenticated request returns 401.
  - Updating institution_name is reflected in /api/v1/auth/me immediately.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, get_db
from app.models.persistence import User


@pytest.fixture
def client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(main, "initialize_database", lambda: None)
    main.app.dependency_overrides[get_db] = override_get_db

    with TestClient(main.app) as http:
        # Register a user to work with
        resp = http.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Original Name",
                "institution_name": "Original University",
                "email": "profile@example.com",
                "password": "test-password-123",
            },
        )
        assert resp.status_code == 201
        yield http, TestSessionLocal

    main.app.dependency_overrides.clear()
    engine.dispose()


def test_patch_profile_updates_name_and_institution(client):
    http, session_local = client

    response = http.patch(
        "/api/v1/auth/profile",
        json={"full_name": "Updated Name", "institution_name": "New University"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "Updated Name"
    assert body["institution_name"] == "New University"
    # Email must not change
    assert body["email"] == "profile@example.com"


def test_patch_profile_persists_to_database(client):
    http, session_local = client

    http.patch(
        "/api/v1/auth/profile",
        json={"full_name": "DB Persisted Name", "institution_name": "DB Persisted Uni"},
    )

    with session_local() as db:
        user = db.scalar(select(User).where(User.email == "profile@example.com"))
        assert user is not None
        assert user.full_name == "DB Persisted Name"
        assert user.institution_name == "DB Persisted Uni"


def test_patch_profile_reflected_in_me_endpoint(client):
    http, _ = client

    http.patch(
        "/api/v1/auth/profile",
        json={"full_name": "Reflected Name", "institution_name": "Reflected Uni"},
    )

    me = http.get("/api/v1/auth/me").json()
    assert me["full_name"] == "Reflected Name"
    assert me["institution_name"] == "Reflected Uni"


def test_patch_profile_rejects_blank_institution(client):
    http, _ = client

    response = http.patch(
        "/api/v1/auth/profile",
        json={"full_name": "Some Name", "institution_name": "   "},
    )

    assert response.status_code == 422


def test_patch_profile_rejects_blank_name(client):
    http, _ = client

    response = http.patch(
        "/api/v1/auth/profile",
        json={"full_name": "", "institution_name": "Some University"},
    )

    assert response.status_code == 422


def test_patch_profile_requires_authentication():
    # Fresh client with no cookie.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(main.app) as http:
            response = http.patch(
                "/api/v1/auth/profile",
                json={"full_name": "X", "institution_name": "Y"},
            )
            assert response.status_code == 401
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


def test_patch_profile_strips_whitespace(client):
    http, session_local = client

    http.patch(
        "/api/v1/auth/profile",
        json={"full_name": "  Trimmed Name  ", "institution_name": "  Trimmed Uni  "},
    )

    with session_local() as db:
        user = db.scalar(select(User).where(User.email == "profile@example.com"))
        assert user.full_name == "Trimmed Name"
        assert user.institution_name == "Trimmed Uni"
