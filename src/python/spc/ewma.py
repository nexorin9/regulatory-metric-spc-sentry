"""
EWMA Module - 指数加权移动平均计算模块
公式: EWMA_t = λ * x_t + (1-λ) * EWMA_{t-1}
支持批量计算和递归计算两种模式
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Optional, List, Tuple
import warnings


@dataclass(frozen=True)
class EWMAParams:
    """EWMA 参数配置（不可变数据类）"""
    lambda_: float       # 衰减因子 λ (0 < λ <= 1)
    initial_value: Optional[float]  # 初始值 EWMA_0，若为 None 则使用 x_0
    n_samples: int       # 样本数量


@dataclass(frozen=True)
class EWMAResult:
    """EWMA 计算结果（不可变数据类）"""
    metric_name: str
    ewma_values: np.ndarray       # EWMA 序列
    dates: np.ndarray             # 对应日期
    original_values: np.ndarray   # 原始 x_t 值
    params: EWMAParams            # 使用的参数
    收敛_check: bool               # 是否满足收敛条件


def compute_ewma(
    values: np.ndarray,
    lambda_: float = 0.3,
    initial_value: Optional[float] = None,
    return_all: bool = True
) -> Tuple[np.ndarray, bool]:
    """
    批量计算 EWMA 序列（等比数列求和验证收敛性）

    公式: EWMA_t = λ * x_t + (1-λ) * EWMA_{t-1}

    Args:
        values: 原始数据序列 x_t
        lambda_: 衰减因子 λ，默认 0.3 (0 < λ <= 1)
        initial_value: 初始值 EWMA_0，若为 None 则使用 x_0
        return_all: 是否返回全部 EWMA 值，若为 False 仅返回最后一个

    Returns:
        Tuple[np.ndarray, bool]: (ewma序列或最后一个值, 是否收敛)

    Raises:
        ValueError: λ 不在有效范围或数据不足
    """
    if not 0 < lambda_ <= 1:
        raise ValueError(f"lambda_ 必须在 (0, 1] 范围内，当前值: {lambda_}")

    if len(values) == 0:
        raise ValueError("数据序列为空")

    n = len(values)

    # 初始化 EWMA 序列
    ewma = np.zeros(n)

    if initial_value is None:
        ewma[0] = values[0]
    else:
        ewma[0] = initial_value

    # 递归计算 EWMA_t = λ * x_t + (1-λ) * EWMA_{t-1}
    for t in range(1, n):
        ewma[t] = lambda_ * values[t] + (1 - lambda_) * ewma[t - 1]

    # 验证收敛性：等比数列求和
    # 当 t → ∞ 时，EWMA_t → μ (若数据均值恒定)
    # 收敛条件检查：|1 - λ| < 1 （即 λ > 0），总是满足
    # 更严格的检查：EWMA 序列方差收敛
    收敛 = _check_convergence(ewma, lambda_, n)

    if return_all:
        return ewma, 收敛
    else:
        return ewma[-1:], 收敛


def _check_convergence(ewma: np.ndarray, lambda_: float, n: int) -> bool:
    """
    检查 EWMA 序列是否收敛

    收敛条件：
    1. λ 在 (0, 1] 范围内（保证 |1-λ| < 1）
    2. EWMA 序列的后半部分方差小于前半部分（趋于稳定）

    Args:
        ewma: EWMA 序列
        lambda_: 衰减因子
        n: 样本数

    Returns:
        bool: 是否满足收敛条件
    """
    if lambda_ <= 0 or lambda_ > 1:
        return False

    if n < 3:
        return True  # 数据太少，默认收敛

    # 分半检查：后半段方差应小于前半段（趋于稳定）
    mid = n // 2
    first_half_var = np.var(ewma[:mid], ddof=1) if mid > 1 else 0
    second_half_var = np.var(ewma[mid:], ddof=1) if (n - mid) > 1 else 0

    # 若后半段方差显著大于前半段，可能不收敛
    if first_half_var > 0 and second_half_var > first_half_var * 10:
        return False

    return True


def compute_ewma_by_metric(
    df: pd.DataFrame,
    metric_name: str,
    lambda_: float = 0.3,
    initial_value: Optional[float] = None,
    date_col: str = "date",
    value_col: str = "value",
    metric_col: str = "metric_name"
) -> EWMAResult:
    """
    计算指定指标的 EWMA 序列

    Args:
        df: DataFrame，需包含指标名、日期、值列
        metric_name: 指标名
        lambda_: 衰减因子，默认 0.3
        initial_value: 初始值，若为 None 则使用第一个值
        date_col: 日期列名，默认 "date"
        value_col: 值列名，默认 "value"
        metric_col: 指标名列名，默认 "metric_name"

    Returns:
        EWMAResult: EWMA 计算结果

    Raises:
        ValueError: 指标不存在或数据不足
    """
    mask = df[metric_col] == metric_name
    if not mask.any():
        raise ValueError(f"指标 '{metric_name}' 不存在")

    # 提取并排序数据（按日期升序）
    metric_df = df.loc[mask].sort_values(date_col)
    dates = metric_df[date_col].values
    values = metric_df[value_col].values

    if len(values) < 2:
        raise ValueError(f"指标 '{metric_name}' 数据不足（需要至少 2 期）")

    ewma_values, 收敛 = compute_ewma(values, lambda_=lambda_, initial_value=initial_value)

    params = EWMAParams(
        lambda_=lambda_,
        initial_value=initial_value if initial_value is not None else values[0],
        n_samples=len(values)
    )

    return EWMAResult(
        metric_name=metric_name,
        ewma_values=ewma_values,
        dates=dates,
        original_values=values,
        params=params,
        收敛_check=收敛
    )


def compute_ewma_recursive(
    values: np.ndarray,
    lambda_: float = 0.3,
    initial_value: Optional[float] = None
) -> np.ndarray:
    """
    递归计算 EWMA（逐期返回，常用于实时流处理）

    与 compute_ewma 的区别：此函数强调递归/流式处理场景

    Args:
        values: 原始数据序列
        lambda_: 衰减因子
        initial_value: 初始值

    Returns:
        np.ndarray: EWMA 序列
    """
    if len(values) == 0:
        return np.array([])

    ewma = np.zeros(len(values))

    if initial_value is None:
        ewma[0] = values[0]
    else:
        ewma[0] = initial_value

    for t in range(1, len(values)):
        ewma[t] = lambda_ * values[t] + (1 - lambda_) * ewma[t - 1]

    return ewma


def verify_ewma_math(lambda_: float, n: int) -> dict:
    """
    验证 EWMA 的数学性质（等比数列求和）

    EWMA 可以展开为：
    EWMA_n = λ * Σ_{i=0}^{n-1} (1-λ)^i * x_{n-i} + (1-λ)^n * EWMA_0

    收敛性：当 n → ∞ 时，(1-λ)^n → 0（因 0 < λ <= 1）

    Returns:
        dict: 包含验证结果的字典
    """
    if not 0 < lambda_ <= 1:
        raise ValueError(f"lambda_ 必须在 (0, 1] 范围内")

    # 权重和（理论上等于 1/λ，实际是有限和）
    # 无限等比数列和 = 1 / λ
    infinite_sum = 1 / lambda_ if lambda_ > 0 else float('inf')

    # 前 n 项和（实际权重和）
    # S_n = λ * (1 - (1-λ)^n) / λ = 1 - (1-λ)^n
    finite_sum_factor = 1 - (1 - lambda_) ** n

    return {
        "lambda": lambda_,
        "n": n,
        "infinite_weight_sum": infinite_sum,
        "finite_weight_sum_factor": finite_sum_factor,
        "tail_weight": (1 - lambda_) ** n,
        "is_converged": (1 - lambda_) ** n < 1e-10
    }


if __name__ == "__main__":
    # 简单演示：已知序列的 EWMA 计算
    # 序列: [10, 12, 11, 13, 15], λ = 0.3
    # EWMA_0 = 10
    # EWMA_1 = 0.3 * 12 + 0.7 * 10 = 3.6 + 7 = 10.6
    # EWMA_2 = 0.3 * 11 + 0.7 * 10.6 = 3.3 + 7.42 = 10.72

    test_values = np.array([10.0, 12.0, 11.0, 13.0, 15.0])
    lambda_ = 0.3

    ewma, 收敛 = compute_ewma(test_values, lambda_=lambda_)

    print(f"原始序列: {test_values}")
    print(f"EWMA 序列 (λ={lambda_}): {ewma}")
    print(f"收敛: {收敛}")

    # 数学验证
    verify_result = verify_ewma_math(lambda_, len(test_values))
    print(f"\n数学验证:")
    print(f"  无限权重和: {verify_result['infinite_weight_sum']:.4f}")
    print(f"  有限n项尾权重: {verify_result['tail_weight']:.6f}")
    print(f"  已收敛: {verify_result['is_converged']}")