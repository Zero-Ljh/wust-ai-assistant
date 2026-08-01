from config.settings import settings


def test_new_quality_settings_exist():
    assert settings.ultra_long_threshold == 50000
    assert settings.max_context_chars == 30000
    assert settings.llm_timeout == 60
    assert settings.llm_max_retries == 3
    assert settings.send_interval == 0.5
    assert settings.image_cache_ttl == 3600
