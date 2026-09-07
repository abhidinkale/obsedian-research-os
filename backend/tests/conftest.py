import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.adapters.registry import MarketAdapterRegistry


@pytest.fixture(autouse=True)
def init_adapters():
    """Ensure market adapters are initialized for every test."""
    MarketAdapterRegistry.initialize()


@pytest.fixture
async def async_client():
    """Provides an ASGI async HTTP test client."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
