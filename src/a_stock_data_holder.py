# -*- coding: utf-8 -*-
"""
A-stock-data 筹码数据模块 — 基于 a-stock-data skill 的东财数据中心

提供：
  - holder_num_change: 股东户数变化（筹码集中度代理指标）
  - 可作为 ChipDistribution 的 fallback，当 Tushare/Akshare 筹码接口失败时补充筹码相关数据
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import requests

logger = logging.getLogger(__name__)

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
DATACENTER_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"


def _eastmoney_datacenter(
    report_name: str,
    columns: str = "ALL",
    filter_str: str = "",
    page_size: int = 50,
    sort_columns: str = "",
    sort_types: str = "-1",
) -> List[Dict[str, Any]]:
    params = {
        "reportName": report_name,
        "columns": columns,
        "filter": filter_str,
        "pageNumber": "1",
        "pageSize": str(page_size),
        "sortColumns": sort_columns,
        "sortTypes": sort_types,
        "source": "WEB",
        "client": "WEB",
    }
    r = requests.get(DATACENTER_URL, params=params, headers={"User-Agent": UA}, timeout=15)
    d = r.json()
    if d.get("result") and d["result"].get("data"):
        return d["result"]["data"]
    return []


def holder_num_change(code: str, page_size: int = 10) -> List[Dict[str, Any]]:
    """
    股东户数变化（筹码集中度）

    返回: [{date, holder_num, change_num, change_ratio, avg_shares}]
    - holder_num: 股东户数
    - change_ratio: 变化比例%（负数=筹码集中，正数=筹码分散）
    - avg_shares: 人均持股
    """
    data = _eastmoney_datacenter(
        "RPT_HOLDERNUMLATEST",
        filter_str=f'(SECURITY_CODE="{code}")',
        page_size=page_size,
        sort_columns="END_DATE",
        sort_types="-1",
    )
    rows = []
    for row in data:
        rows.append({
            "date": str(row.get("END_DATE", ""))[:10],
            "holder_num": row.get("HOLDER_NUM", 0),
            "change_num": row.get("HOLDER_NUM_CHANGE", 0),
            "change_ratio": row.get("HOLDER_NUM_RATIO", 0),
            "avg_shares": row.get("AVG_FREE_SHARES", 0),
        })
    return rows


def build_chip_holder_context(code: str, stock_name: str = "") -> Optional[Dict[str, Any]]:
    """
    从东财数据中心获取筹码相关数据，构建可直接注入 enhanced['chip'] 的字典。

    当 chip_data 为 None 时调用此函数作为 fallback。
    """
    try:
        holders = holder_num_change(code, page_size=3)
    except Exception as exc:
        logger.warning("[AStockData] 股东户数获取失败 %s: %s", code, exc)
        return None

    if not holders:
        return None

    latest = holders[0]
    holder_num = latest.get("holder_num", 0)
    change_ratio = latest.get("change_ratio", 0)
    avg_shares = latest.get("avg_shares", 0)

    # 筹码状态判断
    if change_ratio < -10:
        chip_status = "筹码快速集中（股东户数减少超过10%）"
    elif change_ratio < -5:
        chip_status = "筹码趋于集中（股东户数减少5-10%）"
    elif change_ratio < -1:
        chip_status = "筹码略微集中"
    elif change_ratio > 10:
        chip_status = "筹码快速分散（股东户数增加超过10%）"
    elif change_ratio > 5:
        chip_status = "筹码趋于分散（股东户数增加5-10%）"
    elif change_ratio > 1:
        chip_status = "筹码略微分散"
    else:
        chip_status = "筹码基本稳定"

    logger.info(
        "[AStockData] %s(%s) 股东户数: %s, 变化: %.2f%%, %s",
        stock_name, code, f"{holder_num:,}", change_ratio, chip_status,
    )

    return {
        "holder_num": holder_num,
        "holder_num_fmt": f"{holder_num:,}",
        "holder_change_ratio": round(change_ratio, 2),
        "holder_change_direction": "集中" if change_ratio < 0 else "分散",
        "avg_shares": avg_shares,
        "holder_date": latest.get("date", ""),
        "chip_status": chip_status,
        "source": "东财·股东户数(a-stock-data)",
    }
