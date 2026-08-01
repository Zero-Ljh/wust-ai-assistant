"""图片搜索 — 搜狗优先，适配国内网络。"""

import logging
import re
import json
import time

logger = logging.getLogger(__name__)

_cache: dict[str, tuple[list[str], float]] = {}
_cache_ttl: int = 3600  # 由 settings 注入


def search_images(query: str, max_results: int = 3) -> list[str]:
    """搜索网络图片（缓存 + 搜狗→Bing→DDG 轮询）。"""
    from config.settings import settings
    global _cache_ttl
    _cache_ttl = settings.image_cache_ttl

    now = time.time()
    hit = _cache.get(query)
    if hit and now - hit[1] < _cache_ttl:
        return hit[0][:max_results]

    for engine in (_search_sogou, _search_bing, _search_ddg):
        try:
            urls = engine(query, max_results)
            if urls:
                _cache[query] = (urls, now)
                return urls[:max_results]
        except Exception:
            continue
    return []


def _search_sogou(query: str, max_results: int) -> list[str]:
    """搜狗图片搜索。"""
    try:
        import httpx
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        r = httpx.get(
            "https://pic.sogou.com/pics",
            params={"query": query, "mode": 1},
            headers=headers,
            follow_redirects=True,
            timeout=15,
        )
        if r.status_code != 200:
            return []

        urls = []

        # 搜狗把图片数据放在 window.__INITIAL_STATE__ 的 JSON 里
        # 用大括号计数提取完整 JSON（非贪婪正则 `{.*?}` 会匹配不全）
        state_start = r.text.find("window.__INITIAL_STATE__")
        if state_start >= 0:
            brace_start = r.text.find("{", state_start)
            if brace_start >= 0:
                depth = 0
                end = brace_start
                for i, c in enumerate(r.text[brace_start:]):
                    if c == "{": depth += 1
                    elif c == "}": depth -= 1
                    if depth == 0:
                        end = brace_start + i + 1
                        break
                try:
                    data = json.loads(r.text[brace_start:end])
                    items = data.get("searchList", {}).get("searchList", [])
                    for item in items:
                        # 优先用搜狗自家 CDN 的 thumbUrl（防盗链弱），picUrl 可能被拦
                        url = item.get("thumbUrl", "") or item.get("picUrl", "")
                        if url and url.startswith("http"):
                            urls.append(url)
                except Exception:
                    pass

        # 兜底：从 thumbUrl / picUrl 正则提取（thumbUrl 优先）
        if not urls:
            urls = re.findall(r'"thumbUrl"\s*:\s*"([^"]+)"', r.text)
        if not urls:
            urls = re.findall(r'"picUrl"\s*:\s*"([^"]+)"', r.text)

        # 去重、过滤、去转义
        seen = set()
        result = []
        for u in urls:
            u = u.replace("\\", "").replace("\\/", "/")
            if u not in seen and u.startswith("http") and not u.endswith(".svg"):
                seen.add(u)
                result.append(u)

        return result[:max_results]

    except Exception as e:
        logger.debug("搜狗搜索失败: %s", e)
        return []


def _search_bing(query: str, max_results: int) -> list[str]:
    """Bing 图片搜索（兜底，国内可访问）。"""
    try:
        import httpx
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        r = httpx.get(
            "https://www.bing.com/images/search",
            params={"q": query, "form": "HDRSC2"},
            headers=headers,
            follow_redirects=True,
            timeout=15,
        )
        if r.status_code != 200:
            return []
        # murl 是原图地址
        urls = re.findall(r'murl&quot;:&quot;(https?://[^&"]+)', r.text)
        if not urls:
            urls = re.findall(r'"murl":"(https?://[^"]+)"', r.text)
        seen, out = set(), []
        for u in urls:
            u = u.replace("\\/", "/").replace("&amp;", "&")
            if u not in seen and u.startswith("http") and not u.endswith(".svg"):
                seen.add(u)
                out.append(u)
        return out[:max_results]
    except Exception as e:
        logger.debug("Bing 搜索失败: %s", e)
        return []


def _search_ddg(query: str, max_results: int) -> list[str]:
    """DuckDuckGo 图片搜索（备用）。"""
    try:
        import httpx
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
            "Referer": "https://duckduckgo.com/",
        }
        resp = httpx.get("https://duckduckgo.com/", params={"q": query}, headers=headers, timeout=10)
        vqd_match = re.search(r'vqd=([\d-]+)', resp.text)
        if not vqd_match:
            return []

        resp = httpx.get(
            "https://duckduckgo.com/i.js",
            headers=headers,
            params={"q": query, "o": "json", "vqd": vqd_match.group(1), "f": ",,,,,", "p": "1"},
            timeout=10,
        )
        if resp.status_code != 200:
            return []
        return [r["image"] for r in resp.json().get("results", []) if r.get("image")][:max_results]

    except Exception as e:
        logger.debug("DDG 搜索失败: %s", e)
        return []
