"""
Phase 1 integration tests — auth, tenant, RBAC.
Run: pytest tests/ -v
"""
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from app.main import app


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac


# ── Auth tests ────────────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


@pytest.mark.anyio
async def test_register_and_login(client):
    # Register
    r = await client.post("/api/v1/auth/register", json={
        "email": "test@clinic.in",
        "password": "Test@1234",
        "full_name": "Test Owner",
    })
    assert r.status_code == 200
    assert r.json()["success"] is True

    # Login
    r = await client.post("/api/v1/auth/login", json={
        "email": "test@clinic.in",
        "password": "Test@1234",
    })
    assert r.status_code == 200
    data = r.json()["data"]
    assert "access_token" in data
    return data["access_token"]


@pytest.mark.anyio
async def test_duplicate_register(client):
    payload = {"email": "dup@clinic.in", "password": "Test@1234", "full_name": "Dup"}
    await client.post("/api/v1/auth/register", json=payload)
    r = await client.post("/api/v1/auth/register", json=payload)
    assert r.status_code == 409


@pytest.mark.anyio
async def test_me_requires_auth(client):
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401


@pytest.mark.anyio
async def test_create_tenant(client):
    # Register + login
    await client.post("/api/v1/auth/register", json={
        "email": "owner@testclinic.in",
        "password": "Owner@1234",
        "full_name": "Clinic Owner",
    })
    login = await client.post("/api/v1/auth/login", json={
        "email": "owner@testclinic.in",
        "password": "Owner@1234",
    })
    token = login.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create tenant
    r = await client.post("/api/v1/tenants", json={
        "name": "Test Clinic",
        "slug": "test-clinic-unique",
        "business_type": "clinic",
        "timezone": "Asia/Kolkata",
    }, headers=headers)
    assert r.status_code == 200
    assert r.json()["data"]["slug"] == "test-clinic-unique"
