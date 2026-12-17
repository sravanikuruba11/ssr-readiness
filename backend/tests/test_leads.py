"""
Tests for POST /api/v1/leads  (Part A — Lead persistence)

Verifies:
  - Consent-based submission is persisted to the database.
  - Submitting without consent returns 400.
  - Duplicate email submissions are accepted (re-submit with updated designation).
  - Blank/whitespace-only fields are rejected with 422.
  - Email is normalised to lower-case.
  - Unauthenticated requests return 401.
  - The response body never exposes password hashes or internal IDs.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, get_db
from app.models.persistence import LeadRecord


# ── shared fixture ────────────────────────────────────────────────────────────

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
        resp = http.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Lead Tester",
                "institution_name": "Test University",
                "email": "leads@example.com",
                "password": "test-password-123",
            },
        )
        assert resp.status_code == 201
        yield http, TestSessionLocal

    main.app.dependency_overrides.clear()
    engine.dispose()


VALID_LEAD = {
    "name": "Dr. Test Person",
    "official_email": "contact@institution.edu",
    "institution": "Test University",
    "designation": "IQAC Coordinator",
    "consent": True,
}


# ── persistence ───────────────────────────────────────────────────────────────

def test_lead_is_persisted_to_database(client):
    http, session_local = client

    response = http.post("/api/v1/leads", json=VALID_LEAD)

    assert response.status_code == 201
    assert response.json() == {"status": "received"}

    with session_local() as db:
        record = db.scalar(
            select(LeadRecord).where(LeadRecord.official_email == "contact@institution.edu")
        )
        assert record is not None
        assert record.name == "Dr. Test Person"
        assert record.institution == "Test University"
        assert record.designation == "IQAC Coordinator"
        assert record.consent is True


def test_lead_email_is_stored_lower_cased(client):
    http, session_local = client
    lead = {**VALID_LEAD, "official_email": "UPPER@INSTITUTION.EDU"}

    http.post("/api/v1/leads", json=lead)

    with session_local() as db:
        record = db.scalar(
            select(LeadRecord).where(LeadRecord.official_email == "upper@institution.edu")
        )
        assert record is not None, "Email should be normalised to lower-case before storage"


def test_duplicate_email_submission_is_accepted(client):
    http, session_local = client

    first = http.post("/api/v1/leads", json=VALID_LEAD)
    second = http.post(
        "/api/v1/leads",
        json={**VALID_LEAD, "designation": "Updated Role"},
    )

    assert first.status_code == 201
    assert second.status_code == 201

    with session_local() as db:
        rows = db.execute(
            select(LeadRecord).where(LeadRecord.official_email == "contact@institution.edu")
        ).scalars().all()
        assert len(rows) == 2, "Both submissions should be stored"
        designations = {r.designation for r in rows}
        assert "IQAC Coordinator" in designations
        assert "Updated Role" in designations


# ── consent gate ──────────────────────────────────────────────────────────────

def test_lead_without_consent_returns_400(client):
    http, _ = client
    lead = {**VALID_LEAD, "consent": False}

    response = http.post("/api/v1/leads", json=lead)

    assert response.status_code == 400
    assert "consent" in response.json()["detail"].lower()


def test_lead_without_consent_is_not_persisted(client):
    http, session_local = client
    lead = {**VALID_LEAD, "official_email": "noconsent@example.com", "consent": False}

    http.post("/api/v1/leads", json=lead)

    with session_local() as db:
        record = db.scalar(
            select(LeadRecord).where(LeadRecord.official_email == "noconsent@example.com")
        )
        assert record is None


# ── field validation ──────────────────────────────────────────────────────────

def test_blank_name_is_rejected(client):
    http, _ = client
    response = http.post("/api/v1/leads", json={**VALID_LEAD, "name": "   "})
    assert response.status_code == 422


def test_blank_institution_is_rejected(client):
    http, _ = client
    response = http.post("/api/v1/leads", json={**VALID_LEAD, "institution": ""})
    assert response.status_code == 422


def test_blank_designation_is_rejected(client):
    http, _ = client
    response = http.post("/api/v1/leads", json={**VALID_LEAD, "designation": ""})
    assert response.status_code == 422


def test_invalid_email_is_rejected(client):
    http, _ = client
    response = http.post("/api/v1/leads", json={**VALID_LEAD, "official_email": "not-an-email"})
    assert response.status_code == 422


# ── auth guard ────────────────────────────────────────────────────────────────

def test_unauthenticated_lead_submission_returns_401():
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
            response = http.post("/api/v1/leads", json=VALID_LEAD)
            assert response.status_code == 401
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()
