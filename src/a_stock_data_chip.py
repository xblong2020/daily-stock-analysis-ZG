# -*- coding: utf-8 -*-
"""基于 pywencai (问财) 的筹码分布数据获取模块"""
from __future__ import annotations
import logging
from typing import Any, Dict, Optional
import pywencai
from data_provider.realtime_types import ChipDistribution

logger = logging.getLogger(__name__)


def query_chip_distribution_wencai(code: str) -> Optional[Dict[str, Any]]:
    try:
        query = f"{code} 筹码分布 获利比例 平均成本 90%成本集中度"
        result = pywencai.get(query=query, loop=True)
        if not isinstance(result, dict) or "tableV1" not in result:
            return None
        df = result["tableV1"]
        if df is None or df.empty:
            return None
        row = df.iloc[0]
        return {
            "concentration_90": float(row.get("集中度90", 0) or 0) / 100,
            "concentration_70": float(row.get("集中度70", 0) or 0) / 100,
            "avg_cost": float(row.get("平均成本", 0) or 0),
            "profit_ratio": float(row.get("收盘获利", 0) or 0) / 100,
            "cost_90_high": float(row.get("90%成本上限", 0) or 0),
            "cost_90_low": float(row.get("90%成本下限", 0) or 0),
            "date": str(row.get("时间区间", "") or ""),
        }
    except Exception as exc:
        logger.warning("[WencaiChip] %s: %s", code, exc)
        return None


def build_chip_from_wencai(code: str) -> Optional[ChipDistribution]:
    data = query_chip_distribution_wencai(code)
    if not data:
        return None
    chip = ChipDistribution(code)
    chip.source = "wencai"
    chip.date = data["date"]
    chip.avg_cost = data["avg_cost"]
    chip.concentration_90 = data["concentration_90"]
    chip.concentration_70 = data["concentration_70"]
    chip.profit_ratio = data["profit_ratio"]
    chip.cost_90_low = data.get("cost_90_low", 0)
    chip.cost_90_high = data.get("cost_90_high", 0)
    logger.info(
        "[WencaiChip] %s: avg=%.2f profit=%.1f%% conc90=%.2f%% conc70=%.2f%% cost_range=[%.2f, %.2f]",
        code, chip.avg_cost, chip.profit_ratio * 100,
        chip.concentration_90 * 100, chip.concentration_70 * 100,
        chip.cost_90_low, chip.cost_90_high,
    )
    return chip
