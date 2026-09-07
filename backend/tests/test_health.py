import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_root_endpoint(async_client: AsyncClient):
    response = await async_client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["app"] == "OBSEDIAN"
    assert data["status"] == "online"
    assert data["api_v1"] == "/api/v1"


@pytest.mark.asyncio
async def test_health_check_endpoint(async_client: AsyncClient):
    response = await async_client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert data["status"] in ["ok", "degraded"]
    assert data["app_name"] == "OBSEDIAN"
    assert data["version"] == "0.1.0"
    assert "database_connected" in data
    assert "components" in data
    assert data["components"]["api_server"] == "healthy"
    assert data["components"]["paper_trading"] == "simulation_mode"

@pytest.mark.asyncio
async def test_markets_endpoint(async_client: AsyncClient):
    response = await async_client.get("/api/v1/markets")
    assert response.status_code == 200
    markets = response.json()
    assert len(markets) == 3
    market_types = [m["market_type"] for m in markets]
    assert "INDIA" in market_types
    assert "US" in market_types
    assert "CRYPTO" in market_types
