import hashlib
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, get_db
from app.models.persistence import AuthSession, User
from app.services import auth as auth_service


@pytest.fixture
def client(monkeypatch):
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

    with TestClient(main.app) as test_client:
        yield test_client, test_session_local
    main.app.dependency_overrides.clear()
    engine.dispose()


def register(client: TestClient, email: str = "person@example.com"):
    return client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test Person",
            "institution_name": "Example University",
            "email": email,
            "password": "correct-horse-battery",
        },
    )


def test_register_hashes_password_and_returns_http_only_session(client):
    http, session_local = client

    response = register(http)

    assert response.status_code == 201
    assert response.json()["email"] == "person@example.com"
    assert "password" not in response.json()
    assert "password_hash" not in response.json()
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "secure" not in cookie
    assert http.get("/api/v1/auth/me").json()["institution_name"] == "Example University"

    with session_local() as db:
        user = db.scalar(select(User).where(User.email == "person@example.com"))
        auth_session = db.scalar(select(AuthSession))
        assert user is not None
        assert user.password_hash != "correct-horse-battery"
        assert auth_session is not None
        assert auth_session.token_hash != http.cookies["ssr_session"]


def test_duplicate_registration_and_invalid_password_are_rejected(client):
    http, _ = client

    assert register(http).status_code == 201
    duplicate = register(http)
    assert duplicate.status_code == 409

    http.post("/api/v1/auth/logout")
    invalid_login = http.post(
        "/api/v1/auth/login",
        json={"email": "person@example.com", "password": "wrong-password"},
    )
    assert invalid_login.status_code == 401
    assert invalid_login.json()["detail"] == "Invalid email or password."


def test_login_logout_and_protected_endpoint(client):
    http, session_local = client

    register(http)
    http.post("/api/v1/auth/logout")
    assert http.get("/api/v1/auth/me").status_code == 401

    login_response = http.post(
        "/api/v1/auth/login",
        json={"email": "PERSON@example.com", "password": "correct-horse-battery"},
    )
    assert login_response.status_code == 200
    token = http.cookies["ssr_session"]
    with session_local() as db:
        assert db.get(AuthSession, hashlib.sha256(token.encode()).hexdigest())

    assert http.get("/api/v1/auth/me").status_code == 200
    assert http.post("/api/v1/report", json={"result": {}}).status_code == 200
    assert http.post("/api/v1/auth/logout").status_code == 200
    assert http.get("/api/v1/auth/me").status_code == 401
    assert http.post("/api/v1/report", json={"result": {}}).status_code == 401


def test_registration_rejects_untrusted_browser_origin(client):
    http, _ = client

    response = http.post(
        "/api/v1/auth/register",
        headers={"Origin": "https://untrusted.example"},
        json={
            "full_name": "Test Person",
            "institution_name": "Example University",
            "email": "person@example.com",
            "password": "correct-horse-battery",
        },
    )

    assert response.status_code == 403


def test_cross_origin_cookie_samesite_none_enforces_secure(client, monkeypatch):
    http, _ = client
    monkeypatch.setattr(auth_service, "COOKIE_SAMESITE", "none")
    monkeypatch.setattr(auth_service, "COOKIE_SECURE", False)

    response = register(http, email="cross@example.com")

    assert response.status_code == 201
    cookie = response.headers["set-cookie"].lower()
    assert "samesite=none" in cookie
    assert "secure" in cookie
