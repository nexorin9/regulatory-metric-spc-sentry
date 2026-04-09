"""
Baseline Module - 基线计算模块
计算各指标的历史均值μ和标准差σ，支持按指标分组计算和滑动窗口基线
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import Optional, Dict, List
import warnings


@dataclass(frozen=True)
class BaselineParams:
    """基线参数（不可变数据类）"""
    metric_name: str
    mean: float          # μ
    std: float           # σ
    window_size: int     # 用于计算基线的样本数，0 表示使用全部历史数据
    n_samples: int        # 实际使用的样本数
    min_value: float
    max_value: float
    median: float


def compute_baseline(
    df: pd.DataFrame,
    metric_name: Optional[str] = None,
    window_size: int = 0,
    ddof: int = 1
) -> BaselineParams:
    """
    计算单个指标的基线参数（均值μ和标准差σ）

    Args:
        df: DataFrame，需包含 metric_name, date, value 列
        metric_name: 指标名（若为 None，使用 df 中唯一的指标名）
        window_size: 滑动窗口大小，0 表示使用全部数据
        ddof: 标准差计算自由度（默认 1，即样本标准差）

    Returns:
        BaselineParams: 包含 μ, σ, window_size, n_samples 等

    Raises:
        ValueError: 数据不足或指标不存在
    """
    if metric_name is None:
        unique_metrics = df["metric_name"].unique()
        if len(unique_metrics) == 0:
            raise ValueError("数据中没有指标")
        if len(unique_metrics) > 1:
            raise ValueError(f"数据包含多个指标，请指定 metric_name: {list(unique_metrics)}")
        metric_name = unique_metrics[0]

    # 按指标过滤
    mask = df["metric_name"] == metric_name
    if not mask.any():
        raise ValueError(f"指标 '{metric_name}' 不存在")

    values = df.loc[mask, "value"].values

    # 滑动窗口：仅使用最近 N 期数据
    if window_size > 0 and len(values) > window_size:
        values = values[-window_size:]

    if len(values) < 2:
        raise ValueError(f"指标 '{metric_name}' 数据不足（需要至少 2 期）")

    # 计算统计量
    mean = float(np.mean(values))
    std = float(np.std(values, ddof=ddof))
    min_val = float(np.min(values))
    max_val = float(np.max(values))
    median = float(np.median(values))

    # 若标准差为 0（所有值相同），给出警告并设置一个很小的值避免除零
    if std < 1e-10:
        warnings.warn(f"指标 '{metric_name}' 的标准差接近 0，数据可能无波动")
        std = 1e-10

    actual_window = len(values)

    return BaselineParams(
        metric_name=metric_name,
        mean=mean,
        std=std,
        window_size=window_size if window_size > 0 else actual_window,
        n_samples=actual_window,
        min_value=min_val,
        max_value=max_val,
        median=median
    )


def compute_baseline_by_metric(
    df: pd.DataFrame,
    window_size: int = 0,
    ddof: int = 1
) -> Dict[str, BaselineParams]:
    """
    计算 DataFrame 中所有指标的基线参数

    Args:
        df: DataFrame，需包含 metric_name, date, value 列
        window_size: 滑动窗口大小，0 表示使用全部数据
        ddof: 标准差计算自由度

    Returns:
        Dict[str, BaselineParams]: 以指标名为键的基线参数字典

    Raises:
        ValueError: 任何指标数据不足
    """
    metrics = df["metric_name"].unique()
    if len(metrics) == 0:
        raise ValueError("数据中没有指标")

    results = {}
    errors = []

    for metric in metrics:
        try:
            params = compute_baseline(df, metric_name=metric, window_size=window_size, ddof=ddof)
            results[metric] = params
        except Exception as e:
            errors.append(f"指标 '{metric}': {e}")

    if errors:
        raise ValueError("部分指标计算失败:\n" + "\n".join(errors))

    return results


if __name__ == "__main__":
    import sys
    from pathlib import Path

    # 简单演示
    if len(sys.argv) > 1:
        from ..adapters.csv_loader import load_csv

        df = load_csv(sys.argv[1])
        params = compute_baseline(df, window_size=int(sys.argv[2]) if len(sys.argv) > 2 else 0)
        print(f"指标: {params.metric_name}")
        print(f"  均值μ = {params.mean:.4f}")
        print(f"  标准差σ = {params.std:.4f}")
        print(f"  样本数 = {params.n_samples}")
        print(f"  窗口大小 = {params.window_size}")
