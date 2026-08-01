import time
from unittest.mock import patch

from bot.image_search import _cache, search_images


def test_cache_used_on_second_call():
    _cache.clear()
    with patch("bot.image_search._search_sogou", return_value=["http://a.com/1.jpg"]), \
         patch("bot.image_search._search_bing", return_value=[]), \
         patch("bot.image_search._search_ddg", return_value=[]):
        r1 = search_images("校园", 1)
        r2 = search_images("校园", 1)
        assert r1 == r2 == ["http://a.com/1.jpg"]
        assert len(_cache) == 1


def test_cache_expired_after_ttl():
    _cache.clear()
    with patch("bot.image_search._search_sogou", return_value=["http://a.com/1.jpg"]), \
         patch("bot.image_search._search_bing", return_value=[]), \
         patch("bot.image_search._search_ddg", return_value=[]):
        search_images("校园", 1)
        # 伪造过期（settings.image_cache_ttl 默认 3600）
        _cache[next(iter(_cache))] = ([], time.time() - 9999)
        with patch("bot.image_search._search_sogou", return_value=["http://b.com/2.jpg"]), \
             patch("bot.image_search._search_bing", return_value=[]), \
             patch("bot.image_search._search_ddg", return_value=[]):
            r = search_images("校园", 1)
            assert r == ["http://b.com/2.jpg"]
