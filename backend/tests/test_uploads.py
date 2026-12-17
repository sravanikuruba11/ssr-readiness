import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, get_db
from app.models.persistence import AnalysisRecord


@pytest.fixture
def test_database(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    test_session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(
        main,
        "initialize_database",
        lambda: Base.metadata.create_all(bind=engine),
    )
    main.app.dependency_overrides[get_db] = override_get_db
    yield test_session_local
    main.app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def client(test_database):
    with TestClient(main.app) as test_client:
        response = test_client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Test User",
                "institution_name": "Example University",
                "email": "test@example.com",
                "password": "secure-test-password",
            },
        )
        assert response.status_code == 201
        yield test_client


def test_analyze_persists_result_for_institute(client, test_database, monkeypatch):
    monkeypatch.setattr(
        main,
        "extract_text",
        lambda filename, content: content.decode("utf-8"),
    )
    ssr = "Criterion 1 Curricular Aspects Annexure A1 " + ("2022 students " * 30)
    profile = "Institutional Profile " + ("institution profile " * 30)
    files = [
        ("file", ("ssr.docx", ssr.encode(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
        ("profile_file", ("profile.docx", profile.encode(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
        ("evidence_files", ("Annexure-A1.pdf", b"supporting records", "application/pdf")),
    ]

    response = client.post(
        "/api/v1/analyze",
        files=files,
        data={"institution_name": "Example University"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["institution_name"] == "Example University"
    assert result["profile_file"] == "profile.docx"
    assert result["supporting_files"] == ["Annexure-A1.pdf"]
    assert result["section_readiness"][0]["detected"]
    assert not result["evidence_warnings"]
    assert "supporting records" not in response.text

    with test_database() as db:
        record = db.scalar(
            select(AnalysisRecord).where(AnalysisRecord.analysis_id == result["analysis_id"])
        )
        assert record is not None
        assert record.institution_name == "Example University"
        assert record.result == result
        assert "supporting records" not in str(record.result)


def test_combined_upload_size_is_limited(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_BYTES", 10)
    files = [
        ("file", ("ssr.pdf", b"123456", "application/pdf")),
        ("profile_file", ("profile.pdf", b"12345", "application/pdf")),
    ]

    response = client.post(
        "/api/v1/analyze",
        files=files,
        data={"institution_name": "Example University"},
    )

    assert response.status_code == 413
    assert "Combined upload" in response.json()["detail"]


def test_analyze_uses_authenticated_institute(client, monkeypatch):
    monkeypatch.setattr(
        main,
        "extract_text",
        lambda filename, content: "SSR content for authenticated institution",
    )
    response = client.post(
        "/api/v1/analyze",
        files={"file": ("ssr.pdf", b"content", "application/pdf")},
    )

    assert response.status_code == 200
    assert response.json()["institution_name"] == "Example University"
