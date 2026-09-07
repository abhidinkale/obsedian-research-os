from app.core.config import Settings


def test_default_settings():
    settings = Settings()
    assert settings.APP_NAME == "OBSEDIAN"
    assert settings.APP_VERSION == "0.1.0"
    assert settings.API_V1_PREFIX == "/api/v1"
    assert "http://localhost:3000" in settings.CORS_ORIGINS


def test_cors_origins_parsing():
    settings = Settings(CORS_ORIGINS="http://localhost:3000,http://example.com")
    assert settings.CORS_ORIGINS == ["http://localhost:3000", "http://example.com"]
