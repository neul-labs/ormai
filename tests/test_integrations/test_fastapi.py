"""Tests for FastAPI integration (ormai.integrations.fastapi)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import Column, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

from ormai.core.context import Principal
from ormai.integrations.fastapi import OrmAIRouter, mount_ormai
from ormai.middleware.rate_limit import InMemoryBackend, RateLimitConfig, RateLimiter
from ormai.quickstart.sqlalchemy import mount_sqlalchemy
from ormai.utils.defaults import DEFAULT_DEV

Base = declarative_base()


class Customer(Base):
    """Test customer model."""

    __tablename__ = "customers"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    tenant_id = Column(String(50), nullable=False)


@pytest.fixture
def env():
    """Create a real SQLAlchemy toolset and session factory backed by in-memory SQLite."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as session:
        session.add_all(
            [
                Customer(id=1, name="Alice", tenant_id="tenant-a"),
                Customer(id=2, name="Bob", tenant_id="tenant-b"),
            ]
        )
        session.commit()

    mount = mount_sqlalchemy(
        engine=engine,
        models=[Customer],
        profile=DEFAULT_DEV,
        enable_mcp=False,
    )
    return mount.toolset, Session


def test_list_get_and_missing_tool(env):
    toolset, _ = env
    app = FastAPI()
    ormai_router = OrmAIRouter(toolset=toolset)
    app.include_router(ormai_router.router)
    client = TestClient(app)

    list_resp = client.get("/tools")
    assert list_resp.status_code == 200
    schemas = list_resp.json()
    names = {s["name"] for s in schemas}
    assert "db.query" in names

    get_resp = client.get("/tools/db.query")
    assert get_resp.status_code == 200
    assert get_resp.json()["name"] == "db.query"

    missing_resp = client.get("/tools/db.does_not_exist")
    assert missing_resp.status_code == 404


def test_call_endpoints_success_and_failure(env):
    toolset, Session = env
    app = FastAPI()
    ormai_router = OrmAIRouter(
        toolset=toolset,
        get_principal=lambda _req: Principal(tenant_id="tenant-a", user_id="u-1"),
        get_db=lambda _req: Session(),
    )
    app.include_router(ormai_router.router)
    client = TestClient(app)

    call_resp = client.post(
        "/call",
        json={"name": "db.query", "arguments": {"model": "Customer"}},
    )
    assert call_resp.status_code == 200
    data = call_resp.json()
    assert data["success"] is True
    assert len(data["result"]["data"]["data"]) == 1
    assert data["result"]["data"]["data"][0]["name"] == "Alice"

    by_name_resp = client.post(
        "/tools/db.query/call",
        json={"model": "Customer"},
    )
    assert by_name_resp.status_code == 200
    assert by_name_resp.json()["success"] is True
    assert by_name_resp.json()["result"]["data"]["data"][0]["name"] == "Alice"

    fail_resp = client.post(
        "/call",
        json={"name": "db.nonexistent", "arguments": {}},
    )
    assert fail_resp.status_code == 200
    fail_data = fail_resp.json()
    assert fail_data["result"]["success"] is False
    assert fail_data["result"]["error"] is not None


def test_rate_limiter_returns_429_when_exceeded(env):
    toolset, Session = env
    limiter = RateLimiter(
        config=RateLimitConfig(
            requests_per_minute=1,
            requests_per_hour=10,
            burst_limit=1,
        ),
        backend=InMemoryBackend(),
    )
    app = FastAPI()
    ormai_router = OrmAIRouter(
        toolset=toolset,
        get_principal=lambda _req: Principal(tenant_id="tenant-a", user_id="u-rate"),
        get_db=lambda _req: Session(),
        rate_limiter=limiter,
    )
    app.include_router(ormai_router.router)
    client = TestClient(app)

    first = client.post(
        "/call",
        json={"name": "db.query", "arguments": {"model": "Customer"}},
    )
    assert first.status_code == 200

    second = client.post(
        "/call",
        json={"name": "db.query", "arguments": {"model": "Customer"}},
    )
    assert second.status_code == 429
    assert second.json()["detail"]["error"] == "rate_limit_exceeded"
    assert "Retry-After" in second.headers


@pytest.mark.parametrize("is_async", [False, True])
def test_custom_get_principal_sync_and_async(env, is_async):
    toolset, Session = env
    def sync_principal(req: Request) -> Principal:
        return Principal(
            tenant_id=req.headers.get("x-tenant", "tenant-a"),
            user_id="sync-user",
        )

    async def async_principal(req: Request) -> Principal:
        return Principal(
            tenant_id=req.headers.get("x-tenant", "tenant-a"),
            user_id="async-user",
        )

    app = FastAPI()
    ormai_router = OrmAIRouter(
        toolset=toolset,
        get_principal=async_principal if is_async else sync_principal,
        get_db=lambda _req: Session(),
    )
    app.include_router(ormai_router.router)
    client = TestClient(app)

    resp = client.post(
        "/call",
        headers={"x-tenant": "tenant-b"},
        json={"name": "db.query", "arguments": {"model": "Customer"}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert [row["name"] for row in body["result"]["data"]["data"]] == ["Bob"]


def test_mount_ormai_uses_custom_prefix(env):
    toolset, Session = env
    app = FastAPI()
    mount_ormai(
        app,
        toolset,
        prefix="/api/db",
        get_principal=lambda _req: Principal(tenant_id="tenant-a", user_id="u-mount"),
        get_db=lambda _req: Session(),
    )
    client = TestClient(app)

    resp = client.get("/api/db/tools")
    assert resp.status_code == 200
    assert any(t["name"] == "db.query" for t in resp.json())

    call_resp = client.post(
        "/api/db/tools/db.query/call",
        json={"model": "Customer"},
    )
    assert call_resp.status_code == 200
    assert call_resp.json()["success"] is True
    assert call_resp.json()["result"]["data"]["data"][0]["name"] == "Alice"
