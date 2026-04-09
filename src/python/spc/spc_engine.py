"""
SPC Engine Module - SPC 入口模块整合
整合 baseline/ewma/control_limits/rule_engine 为统一 SPC 引擎，提供 run_spc() 入口函数
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass, asdict

from .baseline import compute_baseline, compute_baseline_by_metric, BaselineParams
from .ewma import compute_ewma_by_metric, EWMAResult
from .control_limits import (
    compute_control_limits,
    compute_control_limits_with_events,
    apply_special_events,
    ControlLimitParams,
    AdjustedControlLimits,
    SpecialEvent
)
from .rule_engine import apply_rules, deduplicate_alerts
from .rules import Alert, RuleConfig


@dataclass
class SPCMetricResult:
    """单个指标的分析结果"""
    metric_name: str
    baseline: BaselineParams
    ewma_result: EWMAResult
    control_limits: ControlLimitParams
    adjusted_limits: AdjustedControlLimits
    alerts: List[Alert]
    n_data_points: int
    analysis_window: int  # 用于分析的窗口大小


@dataclass
class SPCConfig:
    """SPC 分析配置"""
    lambda_: float = 0.3          # EWMA 衰减因子
    k: float = 3.0                # 控制限倍数
    window_size: int = 0          # 滑动窗口大小，0 表示使用全部数据
    ddof: int = 1                 # 标准差自由度
    special_events: Optional[List[SpecialEvent]] = None  # 特殊事件列表
    rule_config: Optional[RuleConfig] = None  # 告警规则配置

    @classmethod
    def default(cls) -> "SPCConfig":
        """返回默认配置"""
        return cls()


@dataclass
class SPCResult:
    """SPC 完整分析结果"""
    metrics: Dict[str, SPCMetricResult]  # 以指标名为键的分析结果
    config: SPCConfig                     # 使用的配置
    summary: Dict[str, Any]               # 汇总信息

    def to_dict(self) -> dict:
        """转换为字典格式，便于 JSON 序列化"""
        return {
            "metrics": {
                name: {
                    "metric_name": r.metric_name,
                    "baseline": {
                        "metric_name": r.baseline.metric_name,
                        "mean": r.baseline.mean,
                        "std": r.baseline.std,
                        "window_size": r.baseline.window_size,
                        "n_samples": r.baseline.n_samples,
                        "min_value": r.baseline.min_value,
                        "max_value": r.baseline.max_value,
                        "median": r.baseline.median,
                    },
                    "ewma": {
                        "metric_name": r.ewma_result.metric_name,
                        "ewma_values": [float(v) for v in r.ewma_result.ewma_values],
                        "dates": [str(d) for d in r.ewma_result.dates],
                        "original_values": [float(v) for v in r.ewma_result.original_values],
                        "params": {
                            "lambda_": r.ewma_result.params.lambda_,
                            "initial_value": r.ewma_result.params.initial_value,
                            "n_samples": r.ewma_result.params.n_samples,
                        },
                        "收敛_check": r.ewma_result.收敛_check,
                    },
                    "control_limits": {
                        "metric_name": r.control_limits.metric_name,
                        "ucl": r.control_limits.ucl,
                        "lcl": r.control_limits.lcl,
                        "center_line": r.control_limits.center_line,
                        "k": r.control_limits.k,
                        "lambda_": r.control_limits.lambda_,
                        "sigma": r.control_limits.sigma,
                        "variance_multiplier": r.control_limits.variance_multiplier,
                    },
                    "adjusted_limits": {
                        "metric_name": r.adjusted_limits.metric_name,
                        "original_ucl": r.adjusted_limits.original_ucl,
                        "original_lcl": r.adjusted_limits.original_lcl,
                        "adjusted_ucl": r.adjusted_limits.adjusted_ucl,
                        "adjusted_lcl": r.adjusted_limits.adjusted_lcl,
                        "active_events": r.adjusted_limits.active_events,
                    },
                    "alerts": [a.to_dict() for a in r.alerts],
                    "n_data_points": r.n_data_points,
                    "analysis_window": r.analysis_window,
                }
                for name, r in self.metrics.items()
            },
            "config": {
                "lambda_": self.config.lambda_,
                "k": self.config.k,
                "window_size": self.config.window_size,
                "ddof": self.config.ddof,
                "special_events": [
                    {"name": e.name, "start_date": str(e.start_date), "end_date": str(e.end_date), "放宽倍数": e.放宽倍数}
                    for e in (self.config.special_events or [])
                ],
            },
            "summary": {
                "total_metrics": len(self.metrics),
                "total_alerts": sum(len(r.alerts) for r in self.metrics.values()),
                "critical_alerts": sum(1 for r in self.metrics.values() for a in r.alerts if a.severity.value == "CRITICAL"),
                "warn_alerts": sum(1 for r in self.metrics.values() for a in r.alerts if a.severity.value == "WARN"),
                "info_alerts": sum(1 for r in self.metrics.values() for a in r.alerts if a.severity.value == "INFO"),
                "metrics_with_alerts": sum(1 for r in self.metrics.values() if r.alerts),
            }
        }


def run_spc(
    data: pd.DataFrame,
    config: Optional[SPCConfig] = None,
    metric_names: Optional[List[str]] = None
) -> SPCResult:
    """
    运行 SPC 分析（整合入口函数）

    输入: DataFrame + 配置（λ, k, window_size, rules）
    输出: SPCResult 结果字典（基线参数、EWMA 序列、控制限、告警列表）

    Args:
        data: DataFrame，需包含 metric_name, date, value 列
        config: SPC 配置，若为 None 则使用默认配置
        metric_names: 要分析的指标名列表，若为 None 则分析所有指标

    Returns:
        SPCResult: SPC 分析结果

    Raises:
        ValueError: 数据格式错误或所有指标分析失败
    """
    if config is None:
        config = SPCConfig.default()

    # 验证必要列
    required_cols = {"metric_name", "date", "value"}
    if not required_cols.issubset(data.columns):
        missing = required_cols - set(data.columns)
        raise ValueError(f"数据缺少必要列: {missing}")

    # 确定要分析的指标
    if metric_names is None:
        metric_names = list(data["metric_name"].unique())

    if not metric_names:
        raise ValueError("没有可分析的指标")

    # 按指标分组计算
    results: Dict[str, SPCMetricResult] = {}
    errors: List[str] = []

    for metric_name in metric_names:
        try:
            result = _analyze_single_metric(data, metric_name, config)
            results[metric_name] = result
        except Exception as e:
            errors.append(f"指标 '{metric_name}': {e}")

    if not results:
        raise ValueError(f"所有指标分析失败:\n" + "\n".join(errors))

    # 构建汇总信息
    summary = {
        "total_metrics": len(results),
        "total_alerts": sum(len(r.alerts) for r in results.values()),
        "critical_alerts": sum(1 for r in results.values() for a in r.alerts if a.severity.value == "CRITICAL"),
        "warn_alerts": sum(1 for r in results.values() for a in r.alerts if a.severity.value == "WARN"),
        "info_alerts": sum(1 for r in results.values() for a in r.alerts if a.severity.value == "INFO"),
        "metrics_with_alerts": sum(1 for r in results.values() if r.alerts),
        "errors": errors if errors else None,
    }

    return SPCResult(
        metrics=results,
        config=config,
        summary=summary
    )


def _analyze_single_metric(
    data: pd.DataFrame,
    metric_name: str,
    config: SPCConfig
) -> SPCMetricResult:
    """
    分析单个指标

    Args:
        data: DataFrame
        metric_name: 指标名
        config: SPC 配置

    Returns:
        SPCMetricResult: 单个指标的分析结果

    Raises:
        ValueError: 数据不足或计算失败
    """
    # 过滤该指标的数据
    mask = data["metric_name"] == metric_name
    metric_data = data.loc[mask].copy()

    if len(metric_data) == 0:
        raise ValueError(f"指标 '{metric_name}' 无数据")

    # 确保按日期排序
    metric_data = metric_data.sort_values("date")

    # 1. 计算基线
    baseline = compute_baseline(
        metric_data,
        metric_name=metric_name,
        window_size=config.window_size,
        ddof=config.ddof
    )

    # 2. 计算 EWMA
    ewma_result = compute_ewma_by_metric(
        metric_data,
        metric_name=metric_name,
        lambda_=config.lambda_,
        date_col="date",
        value_col="value",
        metric_col="metric_name"
    )

    # 3. 计算控制限
    control_limits = compute_control_limits(
        mean=baseline.mean,
        std=baseline.std,
        lambda_=config.lambda_,
        k=config.k,
        metric_name=metric_name
    )

    # 4. 应用特殊事件调整
    adjusted_limits = apply_special_events(
        control_limits,
        ewma_result.dates,
        config.special_events
    )

    # 5. 应用告警规则
    rule_config = config.rule_config if config.rule_config else RuleConfig.default()
    alerts = apply_rules(
        ewma_result.ewma_values,
        ewma_result.dates,
        adjusted_limits.adjusted_ucl,
        adjusted_limits.adjusted_lcl,
        metric_name,
        rule_config
    )

    # 6. 去重告警
    alerts = deduplicate_alerts(alerts)

    # 确定分析窗口大小
    if config.window_size > 0:
        analysis_window = min(config.window_size, len(metric_data))
    else:
        analysis_window = len(metric_data)

    return SPCMetricResult(
        metric_name=metric_name,
        baseline=baseline,
        ewma_result=ewma_result,
        control_limits=control_limits,
        adjusted_limits=adjusted_limits,
        alerts=alerts,
        n_data_points=len(metric_data),
        analysis_window=analysis_window
    )


def run_spc_by_metric(
    data: pd.DataFrame,
    metric_name: str,
    lambda_: float = 0.3,
    k: float = 3.0,
    window_size: int = 0,
    special_events: Optional[List[SpecialEvent]] = None,
    rule_config: Optional[RuleConfig] = None
) -> SPCMetricResult:
    """
    分析单个指标的便捷函数

    Args:
        data: DataFrame
        metric_name: 指标名
        lambda_: EWMA 衰减因子
        k: 控制限倍数
        window_size: 滑动窗口大小
        special_events: 特殊事件列表
        rule_config: 告警规则配置

    Returns:
        SPCMetricResult: 单个指标的分析结果
    """
    config = SPCConfig(
        lambda_=lambda_,
        k=k,
        window_size=window_size,
        special_events=special_events,
        rule_config=rule_config
    )

    return _analyze_single_metric(data, metric_name, config)


if __name__ == "__main__":
    # 演示：使用模拟数据运行完整 SPC 分析
    import sys
    from pathlib import Path

    # 尝试加载样本数据
    sample_paths = [
        Path(__file__).parent.parent.parent.parent / "data" / "samples" / "cesarean_rate.csv",
        Path(__file__).parent.parent.parent.parent / "data" / "samples" / "剖宫产率.csv",
    ]

    for sample_path in sample_paths:
        if sample_path.exists():
            print(f"加载样本数据: {sample_path}")
            df = pd.read_csv(sample_path)
            print(f"数据形状: {df.shape}")
            print(f"列名: {list(df.columns)}")
            print(f"指标列表: {df['metric_name'].unique()}")
            print()

            # 运行 SPC 分析
            result = run_spc(df)

            print(f"分析完成:")
            print(f"  指标数: {result.summary['total_metrics']}")
            print(f"  总告警数: {result.summary['total_alerts']}")
            print(f"  严重告警: {result.summary['critical_alerts']}")
            print(f"  警告告警: {result.summary['warn_alerts']}")
            print()

            for metric_name, metric_result in result.metrics.items():
                print(f"指标: {metric_name}")
                print(f"  基线: μ={metric_result.baseline.mean:.2f}, σ={metric_result.baseline.std:.2f}")
                print(f"  控制限: UCL={metric_result.control_limits.ucl:.2f}, LCL={metric_result.control_limits.lcl:.2f}")
                print(f"  告警数: {len(metric_result.alerts)}")
                for alert in metric_result.alerts[:3]:  # 只显示前3个
                    print(f"    [{alert.severity.value}] {alert.date}: {alert.message}")
                if len(metric_result.alerts) > 3:
                    print(f"    ... 还有 {len(metric_result.alerts) - 3} 个告警")
                print()
            break
    else:
        print("未找到样本数据文件")
        print("当前路径:", Path(__file__).parent)
