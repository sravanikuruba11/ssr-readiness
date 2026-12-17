"""
Tests for GET /api/v1/analyses and GET /api/v1/analyses/{id}  (Part B)

Verifies:
  - Paginated list returns items + total + limit + offset.
  - Only analyses belonging to the authenticated user's institution are returned.
  - A second institution cannot read the first institution's analyses.
  - sort=newest/oldest/score_desc/score_asc all work correctly.
  - limit and offset pagination work correctly.
  - GET /api/v1/analyses/{id} returns the full result for a valid owned analysis.
  - GET /api/v1/analyses/{id} returns 404 for a non-existent or cross-institution ID.
  - Unauthenticated access to both endpoints returns 401.
  - The list response does not expose the full result blob (only summary fields).
"""
import uuid
from datetime import datetime, timezone, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, get_db
from app.models.persistence import AnalysisRecord


# ── helpers ───────────────────────────────────────────────────────────────────

def _make_record(institution: str, filename: str, score: int, offset_seconds: int = 0) -> AnalysisRecord:
    """Build an AnalysisRecord for direct DB insertion."""
    result = {
        "analysis_id": str(uuid.uuid4()),
        "filename": filename,
        "overall_score": score,
        "readiness_level": "Work required",
        "institution_name": institution,
        "extracted_characters": 1000,
        "detected_sections": [],
        "section_readiness": [],
        "criteria": [],
        "critical_gaps": [],
        "weak_sections": [],
        "evidence_warnings": [],
        "consistency_warnings": [],
        "priority_actions": [],
        "summary": "Test summary",
        "limitations": [],
        "analysis_method": "deterministic",
        "analysis_version": "heuristic-v1",
        "profile_file": None,
        "supporting_files": [],
    }
    return AnalysisRecord(
        analysis_id=result["analysis_id"],
        institution_name=institution,
        filename=filename,
        overall_score=score,
        readiness_level="Work required",
        result=result,
        created_at=datetime.now(timezone.utc) + timedelta(seconds=offset_seconds),
    )


# ── shared fixture ────────────────────────────────────────────────────────────

@pytest.fixture
def setup(monkeypatch):
    """
    Provides two authenticated clients (institution A and B) plus a DB session
    factory.  Several AnalysisRecords are pre-seeded for institution A.
    """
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

    # Seed analysis records for institution A before the clients connect
    with TestSessionLocal() as db:
        db.add(_make_record("Alpha University", "ssr_2022.pdf", score=80, offset_seconds=0))
        db.add(_make_record("Alpha University", "ssr_2023.pdf", score=55, offset_seconds=1))
        db.add(_make_record("Alpha University", "ssr_draft.docx", score=30, offset_seconds=2))
        # Institution B record — must NOT appear in institution A's list
        db.add(_make_record("Beta College", "beta_ssr.pdf", score=90, offset_seconds=3))
        db.commit()

    with TestClient(main.app) as client_a:
        resp = client_a.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Alpha User",
                "institution_name": "Alpha University",
                "email": "alpha@example.com",
                "password": "alpha-password-123",
            },
        )
        assert resp.status_code == 201

        with TestClient(main.app) as client_b:
            resp = client_b.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Beta User",
                    "institution_name": "Beta College",
                    "email": "beta@example.com",
                    "password": "beta-password-123",
                },
            )
            assert resp.status_code == 201

            yield client_a, client_b, TestSessionLocal

    main.app.dependency_overrides.clear()
    engine.dispose()


# ── list endpoint ─────────────────────────────────────────────────────────────

def test_list_returns_only_own_institution_analyses(setup):
    client_a, _, _ = setup

    response = client_a.get("/api/v1/analyses")

    assert response.status_code == 200
    page = response.json()
    assert page["total"] == 3
    for item in page["items"]:
        assert item["institution_name"] == "Alpha University"


def test_list_cross_institution_isolation(setup):
    _, client_b, _ = setup

    response = client_b.get("/api/v1/analyses")

    assert response.status_code == 200
    page = response.json()
    assert page["total"] == 1
    assert page["items"][0]["institution_name"] == "Beta College"
    # Beta must not see Alpha's records
    filenames = [i["filename"] for i in page["items"]]
    assert "ssr_2022.pdf" not in filenames
    assert "ssr_2023.pdf" not in filenames


def test_list_response_shape(setup):
    client_a, _, _ = setup

    page = client_a.get("/api/v1/analyses?limit=10&offset=0").json()

    assert "items" in page
    assert "total" in page
    assert "limit" in page
    assert "offset" in page
    assert page["limit"] == 10
    assert page["offset"] == 0

    # Each item must have summary fields but NOT the full result blob
    item = page["items"][0]
    assert "analysis_id" in item
    assert "filename" in item
    assert "overall_score" in item
    assert "readiness_level" in item
    assert "created_at" in item
    assert "institution_name" in item
    # Full blob fields must not leak into the summary
    assert "criteria" not in item
    assert "section_readiness" not in item


def test_list_pagination(setup):
    client_a, _, _ = setup

    page1 = client_a.get("/api/v1/analyses?limit=2&offset=0").json()
    page2 = client_a.get("/api/v1/analyses?limit=2&offset=2").json()

    assert len(page1["items"]) == 2
    assert len(page2["items"]) == 1  # only 1 record on page 2
    assert page1["total"] == 3
    assert page2["total"] == 3

    ids_p1 = {i["analysis_id"] for i in page1["items"]}
    ids_p2 = {i["analysis_id"] for i in page2["items"]}
    assert ids_p1.isdisjoint(ids_p2), "Pages must not overlap"


def test_list_sort_newest(setup):
    client_a, _, _ = setup

    page = client_a.get("/api/v1/analyses?sort=newest").json()
    dates = [i["created_at"] for i in page["items"]]

    assert dates == sorted(dates, reverse=True)


def test_list_sort_oldest(setup):
    client_a, _, _ = setup

    page = client_a.get("/api/v1/analyses?sort=oldest").json()
    dates = [i["created_at"] for i in page["items"]]

    assert dates == sorted(dates)


def test_list_sort_score_desc(setup):
    client_a, _, _ = setup

    page = client_a.get("/api/v1/analyses?sort=score_desc").json()
    scores = [i["overall_score"] for i in page["items"]]

    assert scores == sorted(scores, reverse=True)


def test_list_sort_score_asc(setup):
    client_a, _, _ = setup

    page = client_a.get("/api/v1/analyses?sort=score_asc").json()
    scores = [i["overall_score"] for i in page["items"]]

    assert scores == sorted(scores)


def test_list_requires_authentication():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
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
            assert http.get("/api/v1/analyses").status_code == 401
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


# ── single-record endpoint ────────────────────────────────────────────────────

def test_get_analysis_returns_full_result(setup):
    client_a, _, session_local = setup

    # Pick the first record from the list
    page = client_a.get("/api/v1/analyses?sort=newest").json()
    analysis_id = page["items"][0]["analysis_id"]

    response = client_a.get(f"/api/v1/analyses/{analysis_id}")

    assert response.status_code == 200
    body = response.json()
    # Full result blob should include detailed fields
    assert body["analysis_id"] == analysis_id
    assert "criteria" in body
    assert "section_readiness" in body


def test_get_analysis_cross_institution_returns_404(setup):
    client_a, client_b, _ = setup

    # Get an ID that belongs to Beta
    beta_page = client_b.get("/api/v1/analyses").json()
    beta_id = beta_page["items"][0]["analysis_id"]

    # Alpha tries to read Beta's analysis
    response = client_a.get(f"/api/v1/analyses/{beta_id}")

    assert response.status_code == 404


def test_get_analysis_nonexistent_returns_404(setup):
    client_a, _, _ = setup

    response = client_a.get("/api/v1/analyses/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404


def test_get_analysis_requires_authentication():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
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
            assert http.get("/api/v1/analyses/any-id").status_code == 401
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()
