# -*- coding: utf-8 -*-
"""
A-stock-data 新闻搜索 Provider — 基于 a-stock-data skill 的 CLS 财联社接口

数据源：财联社电报（全市场实时资讯，免费，无需 API Key）
通过关键词匹配实现个股新闻过滤。
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Dict, List, Optional

import requests

logger = logging.getLogger(__name__)

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


class AStockDataNewsProvider:
    # BaseSearchProvider interface (lazy import due to circular dependency)

    """A-stock-data 免费新闻搜索提供者（财联社 + 东财快讯）"""

    def __init__(self):
        self._name = "AStockData"
        self._api_keys = []

    @property
    def name(self) -> str:
        return self._name

    def search(self, query: str, max_results: int = 5, days: int = 7):
        from .search_service import SearchResponse
        return self._do_search(query, "", max_results, days)

    @property
    def is_available(self) -> bool:
        return True

    # ------------------------------------------------------------------
    # 底层新闻获取
    # ------------------------------------------------------------------

    @staticmethod
    def _cls_telegraph(page_size: int = 50) -> List[Dict[str, str]]:
        """财联社电报（全市场实时资讯）"""
        url = "https://www.cls.cn/nodeapi/telegraphList"
        params = {"rn": str(page_size), "page": "1"}
        headers = {"User-Agent": UA, "Referer": "https://www.cls.cn/"}
        r = requests.get(url, params=params, headers=headers, timeout=10)
        d = r.json()
        rows: List[Dict[str, str]] = []
        for item in d.get("data", {}).get("roll_data", []):
            rows.append({
                "title": item.get("title", "") or item.get("brief", ""),
                "content": item.get("content", "") or item.get("brief", ""),
                "time": item.get("ctime", ""),
                "source": "财联社",
            })
        return rows

    @staticmethod
    def _eastmoney_global_news(page_size: int = 50) -> List[Dict[str, str]]:
        """东财全球财经快讯（7x24）"""
        url = "https://np-weblist.eastmoney.com/comm/web/getFastNewsList"
        params = {
            "client": "web", "biz": "web_724",
            "fastColumn": "102", "sortEnd": "",
            "pageSize": str(page_size),
        }
        headers = {"User-Agent": UA, "Referer": "https://kuaixun.eastmoney.com/"}
        r = requests.get(url, params=params, headers=headers, timeout=10)
        d = r.json()
        rows: List[Dict[str, str]] = []
        data = d.get("data")
        if data and isinstance(data, dict):
            for item in data.get("fastNewsList", []):
                rows.append({
                    "title": item.get("title", ""),
                    "content": item.get("summary", "")[:200],
                    "time": item.get("showTime", ""),
                    "source": "东财快讯",
                })
        return rows

    @staticmethod
    def _eastmoney_stock_news(code: str, page_size: int = 20) -> List[Dict[str, str]]:
        """东财个股新闻 — 通过搜索页面获取"""
        try:
            url = "https://search-api-web.eastmoney.com/search/jsonp"
            inner_params = json.dumps({
                "uid": "", "keyword": code,
                "type": ["cmsArticleWebOld"],
                "client": "web", "clientType": "web", "clientVersion": "curr",
                "param": {
                    "cmsArticleWebOld": {
                        "searchScope": "", "sort": "default",
                        "pageIndex": 1, "pageSize": page_size,
                        "preTag": "", "postTag": "",
                    }
                },
            }, separators=(",", ":"))
            params = {"cb": "cb", "param": inner_params}
            headers = {"User-Agent": UA, "Referer": "https://so.eastmoney.com/"}
            r = requests.get(url, params=params, headers=headers, timeout=15)
            text = r.text
            json_str = text[text.index("(") + 1 : text.rindex(")")]
            d = json.loads(json_str)

            rows: List[Dict[str, str]] = []
            result = d.get("result", {})
            # Try multiple possible keys
            for key in ("cmsArticleWebOld", "passportWeb", "cmsArticleWeb", "news"):
                items = result.get(key, [])
                if isinstance(items, list) and items:
                    for a in items:
                        rows.append({
                            "title": re.sub(r"<[^>]+>", "", a.get("title", "")),
                            "content": re.sub(r"<[^>]+>", "", a.get("content", ""))[:200],
                            "time": a.get("date", ""),
                            "source": a.get("mediaName", "东方财富"),
                            "url": a.get("url", ""),
                        })
                    if rows:
                        break
            return rows
        except Exception:
            return []

    # ------------------------------------------------------------------
    # _do_search
    # ------------------------------------------------------------------

    def _do_search(
        self, query: str, api_key: str,
        max_results: int, days: int = 7,
    ):
        # Lazy import to avoid circular dependency
        from .search_service import SearchResponse, SearchResult  # type: ignore[import-untyped]

        start_time = time.time()
        results: List[SearchResult] = []

        # 提取 6 位股票代码
        code_match = re.search(r"\b(\d{6})\b", query)
        code = code_match.group(1) if code_match else None

        # 提取股票名称（中文字符）
        name_match = re.search(r"[\u4e00-\u9fff]{2,10}", query)
        stock_name = name_match.group(0) if name_match else ""

        all_news: List[Dict[str, str]] = []

        # 1. 财联社电报（主要来源）
        try:
            cls_list = self._cls_telegraph(page_size=50)
            all_news.extend(cls_list)
        except Exception as exc:
            logger.warning("[AStockData] 财联社电报获取失败: %s", exc)

        # 2. 东财个股新闻（如果有股票代码）
        if code:
            try:
                em_list = self._eastmoney_stock_news(code, page_size=max_results)
                if em_list:
                    all_news.extend(em_list)
            except Exception as exc:
                logger.warning("[AStockData] 东财个股新闻获取失败: %s", exc)

        # 3. 东财全球快讯（备选）
        try:
            em_global = self._eastmoney_global_news(page_size=30)
            if em_global:
                all_news.extend(em_global)
        except Exception as exc:
            logger.warning("[AStockData] 东财全球快讯获取失败: %s", exc)

        if not all_news:
            return SearchResponse(
                query=query, results=[], provider=self._name,
                success=False,
                error_message="所有新闻源均获取失败",
                search_time=time.time() - start_time,
            )

        # 关键词匹配打分（股票代码 + 名称 + 数字代码片段）
        keywords = [kw for kw in re.split(r"[\s,，、]+", (code or "") + " " + stock_name) if len(kw) >= 2]
        # 加入6位代码作为高权重关键词
        if code:
            keywords.insert(0, code)
        scored: List[tuple] = []
        for n in all_news:
            title = n.get("title", "")
            content = n.get("content", "")
            text = (title + " " + content).lower()
            score = sum(1 for kw in keywords if kw.lower() in text) if keywords else 0
            # 代码完全匹配: +10 分
            if code and code in (title + content):
                score += 10
            # 名称匹配: +5 分
            if stock_name and stock_name in (title + content):
                score += 5
            scored.append((score, n))

        scored.sort(key=lambda x: x[0], reverse=True)

        for _, n in scored[:max_results]:
            results.append(SearchResult(
                title=n.get("title", ""),
                snippet=n.get("content", "")[:500],
                url=n.get("url", ""),
                source=n.get("source", "财联社"),
                published_date=n.get("time", ""),
            ))

        return SearchResponse(
            query=query, results=results, provider=self._name,
            success=bool(results), search_time=time.time() - start_time,
        )
