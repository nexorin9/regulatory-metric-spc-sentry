"""
Control Limits Module - EWMA 控制限计算模块
公式: UCL = μ + k * σ * sqrt(λ / (2 - λ))
      LCL = μ - k * σ * sqrt(λ / (2 - λ))
支持「已知特殊事件」标注，临时放宽控制限
"""

import numpy as np
from dataclasses import dataclass
from typing import Optional, List, Dict, Any
from datetime import datetime


@dataclass(frozen=True)
class ControlLimitParams:
    """控制限参数（不可变数据类）"""
    metric_name: str
    ucl: float           # 上控制限
    lcl: float           # 下控制限
    center_line: float   # 中心线 = μ
    k: float             # 控制限倍数（默认3，对应99.7%置信区间）
    lambda_: float       # EWMA 衰减因子
    sigma: float         # 标准差 σ
    variance_multiplier: float  # sqrt(λ/(2-λ))，控制限宽度因子


@dataclass(frozen=True)
class SpecialEvent:
    """特殊事件标注（不可变数据类）"""
    name: str            # 事件名称
    start_date: Any      # 开始日期
    end_date: Any        # 结束日期
    放宽倍数: float = 1.5  # 控制限放宽倍数（默认1.5倍）


@dataclass(frozen=True)
class AdjustedControlLimits:
    """考虑特殊事件调整后的控制限"""
    metric_name: str
    original_ucl: float
    original_lcl: float
    adjusted_ucl: float
    adjusted_lcl: float
    active_events: List[str]  # 当前日期区间内生效的事件名称


def compute_control_limits(
    mean: float,
    std: float,
    lambda_: float,
    k: float = 3.0,
    metric_name: str = ""
) -> ControlLimitParams:
    """
    计算 EWMA 控制限

    公式:
        variance_multiplier = sqrt(λ / (2 - λ))
        UCL = μ + k * σ * variance_multiplier
        LCL = μ - k * σ * variance_multiplier

    Args:
        mean: 历史均值 μ
        std: 历史标准差 σ
        lambda_: EWMA 衰减因子 λ (0 < λ <= 1)
        k: 控制限倍数，默认 3.0（约 99.7% 置信区间）
        metric_name: 指标名称

    Returns:
        ControlLimitParams: 控制限参数

    Raises:
        ValueError: 参数无效
    """
    if lambda_ <= 0 or lambda_ >= 1:
        raise ValueError(f"lambda_ 必须在 (0, 1) 范围内，当前值: {lambda_}")

    if std <= 0:
        raise ValueError(f"std 必须为正数，当前值: {std}")

    if k <= 0:
        raise ValueError(f"k 必须为正数，当前值: {k}")

    # 方差乘数因子
    variance_multiplier = np.sqrt(lambda_ / (2 - lambda_))

    ucl = mean + k * std * variance_multiplier
    lcl = mean - k * std * variance_multiplier

    return ControlLimitParams(
        metric_name=metric_name,
        ucl=float(ucl),
        lcl=float(lcl),
        center_line=float(mean),
        k=float(k),
        lambda_=float(lambda_),
        sigma=float(std),
        variance_multiplier=float(variance_multiplier)
    )


def is_date_in_range(
    date: Any,
    start_date: Any,
    end_date: Any
) -> bool:
    """
    检查日期是否在指定区间内

    Args:
        date: 待检查日期
        start_date: 区间开始日期
        end_date: 区间结束日期

    Returns:
        bool: 是否在区间内
    """
    # 转换为可比较格式
    def to_datetime(d):
        if isinstance(d, datetime):
            return d
        if isinstance(d, str):
            return datetime.fromisoformat(d.replace("Z", "+00:00"))
        return d

    try:
        dt = to_datetime(date)
        start = to_datetime(start_date)
        end = to_datetime(end_date)
        return start <= dt <= end
    except Exception:
        # 若日期解析失败，进行字符串比较
        return str(start_date) <= str(date) <= str(end_date)


def apply_special_events(
    limits: ControlLimitParams,
    dates: np.ndarray,
    special_events: Optional[List[SpecialEvent]] = None
) -> AdjustedControlLimits:
    """
    对控制限应用特殊事件调整

    当日期落在特殊事件区间内时，临时放宽控制限

    Args:
        limits: 原始控制限参数
        dates: 日期序列
        special_events: 特殊事件列表，若为 None 则不调整

    Returns:
        AdjustedControlLimits: 调整后的控制限
    """
    if special_events is None or len(special_events) == 0:
        return AdjustedControlLimits(
            metric_name=limits.metric_name,
            original_ucl=limits.ucl,
            original_lcl=limits.lcl,
            adjusted_ucl=limits.ucl,
            adjusted_lcl=limits.lcl,
            active_events=[]
        )

    active = []
    # 对每个事件检查是否有数据点落在其区间内
    for event in special_events:
        for date in dates:
            if is_date_in_range(date, event.start_date, event.end_date):
                active.append(event.name)
                break

    if not active:
        return AdjustedControlLimits(
            metric_name=limits.metric_name,
            original_ucl=limits.ucl,
            original_lcl=limits.lcl,
            adjusted_ucl=limits.ucl,
            adjusted_lcl=limits.lcl,
            active_events=[]
        )

    # 计算放宽后的控制限：使用所有生效事件中最大的放宽倍数
    max_relaxation = max(event.放宽倍数 for event in special_events if event.name in active)

    # 放宽控制限：扩大 UCL-LCL 区间
    center = limits.center_line
    half_range = (limits.ucl - limits.lcl) / 2 * max_relaxation

    return AdjustedControlLimits(
        metric_name=limits.metric_name,
        original_ucl=limits.ucl,
        original_lcl=limits.lcl,
        adjusted_ucl=center + half_range,
        adjusted_lcl=center - half_range,
        active_events=active
    )


def compute_control_limits_with_events(
    mean: float,
    std: float,
    lambda_: float,
    dates: np.ndarray,
    k: float = 3.0,
    metric_name: str = "",
    special_events: Optional[List[SpecialEvent]] = None
) -> tuple[ControlLimitParams, AdjustedControlLimits]:
    """
    计算控制限并应用特殊事件调整

    Args:
        mean: 历史均值 μ
        std: 历史标准差 σ
        lambda_: EWMA 衰减因子
        dates: 日期序列
        k: 控制限倍数
        metric_name: 指标名称
        special_events: 特殊事件列表

    Returns:
        tuple: (原始控制限, 调整后控制限)
    """
    limits = compute_control_limits(mean, std, lambda_, k, metric_name)
    adjusted = apply_special_events(limits, dates, special_events)
    return limits, adjusted


def get_control_limit_str(limits: ControlLimitParams) -> str:
    """
    获取控制限的可读字符串表示

    Args:
        limits: 控制限参数

    Returns:
        str: 可读字符串
    """
    return (
        f"指标: {limits.metric_name}, "
        f"UCL={limits.ucl:.4f}, CL={limits.center_line:.4f}, LCL={limits.lcl:.4f}, "
        f"k={limits.k}, λ={limits.lambda_}, σ={limits.sigma:.4f}"
    )


if __name__ == "__main__":
    # 演示：已知 μ=50, σ=5, λ=0.3, k=3
    # variance_multiplier = sqrt(0.3 / 1.7) = sqrt(0.1765) ≈ 0.420
    # UCL = 50 + 3 * 5 * 0.420 = 50 + 6.30 = 56.30
    # LCL = 50 - 3 * 5 * 0.420 = 50 - 6.30 = 43.70

    mean = 50.0
    std = 5.0
    lambda_ = 0.3
    k = 3.0

    limits = compute_control_limits(mean, std, lambda_, k, "测试指标")

    print("EWMA 控制限计算演示")
    print(f"  μ (均值) = {mean}")
    print(f"  σ (标准差) = {std}")
    print(f"  λ (衰减因子) = {lambda_}")
    print(f"  k (倍数) = {k}")
    print(f"  variance_multiplier = sqrt(λ/(2-λ)) = {limits.variance_multiplier:.4f}")
    print(f"  UCL = μ + k*σ*sqrt(λ/(2-λ)) = {limits.ucl:.4f}")
    print(f"  CL = {limits.center_line:.4f}")
    print(f"  LCL = μ - k*σ*sqrt(λ/(2-λ)) = {limits.lcl:.4f}")

    # 特殊事件演示
    print("\n特殊事件演示:")
    dates = np.array(["2024-01-01", "2024-06-01", "2024-07-01", "2024-12-01"])
    events = [
        SpecialEvent(name="疫情封控", start_date="2024-06-01", end_date="2024-08-31", 放宽倍数=1.5),
    ]
    adjusted = apply_special_events(limits, dates, events)
    print(f"  原始 UCL={limits.ucl:.4f}, LCL={limits.lcl:.4f}")
    print(f"  调整后 UCL={adjusted.adjusted_ucl:.4f}, LCL={adjusted.adjusted_lcl:.4f}")
    print(f"  生效事件: {adjusted.active_events}")
