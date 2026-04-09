"""
Rule Engine Module - 告警规则引擎
遍历 EWMA 序列，应用所有规则，返回告警列表
"""

import numpy as np
from typing import List, Optional, Tuple, Any
from dataclasses import dataclass

from .rules import (
    Alert,
    AlertType,
    AlertSeverity,
    RuleConfig,
    get_severity_for_point
)


def detect_point_outside(
    ewma_values: np.ndarray,
    dates: np.ndarray,
    ucl: float,
    lcl: float,
    metric_name: str,
    config: RuleConfig
) -> List[Alert]:
    """
    检测单点超出控制限的告警

    Args:
        ewma_values: EWMA 序列
        dates: 日期序列
        ucl: 上控制限
        lcl: 下控制限
        metric_name: 指标名
        config: 规则配置

    Returns:
        List[Alert]: 告警列表
    """
    if not config.point_outside_enabled:
        return []

    alerts = []
    center = (ucl + lcl) / 2

    for i, (ewma, date) in enumerate(zip(ewma_values, dates)):
        if ewma > ucl or ewma < lcl:
            severity = get_severity_for_point(
                ewma, ucl, lcl, config.critical_std_multiplier
            )

            if ewma > ucl:
                message = f"EWMA值 {ewma:.4f} 超出 UCL ({ucl:.4f})，高于上控制限"
            else:
                message = f"EWMA值 {ewma:.4f} 超出 LCL ({lcl:.4f})，低于下控制限"

            alerts.append(Alert(
                alert_type=AlertType.POINT_OUTSIDE,
                severity=severity,
                metric_name=metric_name,
                date=date,
                index=i,
                ewma_value=ewma,
                ucl=ucl,
                lcl=lcl,
                message=message
            ))

    return alerts


def _check_run(
    ewma_values: np.ndarray,
    dates: np.ndarray,
    ucl: float,
    lcl: float,
    metric_name: str,
    config: RuleConfig,
    side: str  # "above" 或 "below"
) -> List[Alert]:
    """
    检测连续 N 点同一侧的告警（RUN 规则）

    Args:
        ewma_values: EWMA 序列
        dates: 日期序列
        ucl: 上控制限
        lcl: 下控制限
        metric_name: 指标名
        config: 规则配置
        side: "above"（上方）或 "below"（下方）

    Returns:
        List[Alert]: 告警列表
    """
    alerts = []
    n = config.run_n
    center = (ucl + lcl) / 2

    for i in range(len(ewma_values) - n + 1):
        window = ewma_values[i:i + n]

        if side == "above":
            # 检查是否都在中心线以上
            if all(v > center for v in window):
                # 找到连续 N 点，判断严重程度
                avg_above_center = np.mean(window) - center
                max_deviation = np.max(window) - center

                if max_deviation > (ucl - center) * 0.5:
                    severity = AlertSeverity.CRITICAL
                else:
                    severity = AlertSeverity.WARN

                alerts.append(Alert(
                    alert_type=AlertType.RUN,
                    severity=severity,
                    metric_name=metric_name,
                    date=dates[i + n - 1],  # 使用最后一个点的日期
                    index=i + n - 1,
                    ewma_value=float(np.mean(window)),
                    ucl=ucl,
                    lcl=lcl,
                    message=f"连续 {n} 点 ({dates[i]}~{dates[i + n - 1]}) 持续在中心线以上，均值={np.mean(window):.4f}"
                ))
        else:
            # 检查是否都在中心线以下
            if all(v < center for v in window):
                avg_below_center = center - np.mean(window)
                max_deviation = center - np.min(window)

                if max_deviation > (center - lcl) * 0.5:
                    severity = AlertSeverity.CRITICAL
                else:
                    severity = AlertSeverity.WARN

                alerts.append(Alert(
                    alert_type=AlertType.RUN,
                    severity=severity,
                    metric_name=metric_name,
                    date=dates[i + n - 1],
                    index=i + n - 1,
                    ewma_value=float(np.mean(window)),
                    ucl=ucl,
                    lcl=lcl,
                    message=f"连续 {n} 点 ({dates[i]}~{dates[i + n - 1]}) 持续在中心线以下，均值={np.mean(window):.4f}"
                ))

    return alerts


def detect_run(
    ewma_values: np.ndarray,
    dates: np.ndarray,
    ucl: float,
    lcl: float,
    metric_name: str,
    config: RuleConfig
) -> List[Alert]:
    """
    检测连续 N 点同一侧的告警（RUN 规则）

    Args:
        ewma_values: EWMA 序列
        dates: 日期序列
        ucl: 上控制限
        lcl: 下控制限
        metric_name: 指标名
        config: 规则配置

    Returns:
        List[Alert]: 告警列表
    """
    if not config.run_enabled:
        return []

    alerts = []
    alerts.extend(_check_run(ewma_values, dates, ucl, lcl, metric_name, config, "above"))
    alerts.extend(_check_run(ewma_values, dates, ucl, lcl, metric_name, config, "below"))

    return alerts


def _check_trend(
    ewma_values: np.ndarray,
    dates: np.ndarray,
    ucl: float,
    lcl: float,
    metric_name: str,
    config: RuleConfig,
    direction: str  # "up"（趋向上限）或 "down"（趋向下限）
) -> List[Alert]:
    """
    检测连续 N 点单调趋向控制限的告警（TREND 规则）

    Args:
        ewma_values: EWMA 序列
        dates: 日期序列
        ucl: 上控制限
        lcl: 下控制限
        metric_name: 指标名
        config: 规则配置
        direction: "up"（趋向上限）或 "down"（趋向下限）

    Returns:
        List[Alert]: 告警列表
    """
    alerts = []
    n = config.trend_n

    for i in range(len(ewma_values) - n + 1):
        window = ewma_values[i:i + n]

        if direction == "up":
            # 检查是否单调递增且趋向上限
            diffs = np.diff(window)
            if all(d > 0 for d in diffs):  # 单调递增
                # 计算最后一个点与上限的距离
                last_to_ucl = ucl - window[-1]
                if last_to_ucl > 0 and last_to_ucl < (ucl - lcl) * 0.3:
                    severity = AlertSeverity.WARN
                    alerts.append(Alert(
                        alert_type=AlertType.TREND,
                        severity=severity,
                        metric_name=metric_name,
                        date=dates[i + n - 1],
                        index=i + n - 1,
                        ewma_value=float(window[-1]),
                        ucl=ucl,
                        lcl=lcl,
                        message=f"连续 {n} 点 ({dates[i]}~{dates[i + n - 1]}) 单调递增趋向上限，EWMA={window[-1]:.4f}，距UCL={last_to_ucl:.4f}"
                    ))
        else:
            # 检查是否单调递减且趋向下限
            diffs = np.diff(window)
            if all(d < 0 for d in diffs):  # 单调递减
                last_to_lcl = window[-1] - lcl
                if last_to_lcl > 0 and last_to_lcl < (ucl - lcl) * 0.3:
                    severity = AlertSeverity.WARN
                    alerts.append(Alert(
                        alert_type=AlertType.TREND,
                        severity=severity,
                        metric_name=metric_name,
                        date=dates[i + n - 1],
                        index=i + n - 1,
                        ewma_value=float(window[-1]),
                        ucl=ucl,
                        lcl=lcl,
                        message=f"连续 {n} 点 ({dates[i]}~{dates[i + n - 1]}) 单调递减趋向下限，EWMA={window[-1]:.4f}，距LCL={last_to_lcl:.4f}"
                    ))

    return alerts


def detect_trend(
    ewma_values: np.ndarray,
    dates: np.ndarray,
    ucl: float,
    lcl: float,
    metric_name: str,
    config: RuleConfig
) -> List[Alert]:
    """
    检测连续 N 点单调趋向控制限的告警（TREND 规则）

    Args:
        ewma_values: EWMA 序列
        dates: 日期序列
        ucl: 上控制限
        lcl: 下控制限
        metric_name: 指标名
        config: 规则配置

    Returns:
        List[Alert]: 告警列表
    """
    if not config.trend_enabled:
        return []

    alerts = []
    alerts.extend(_check_trend(ewma_values, dates, ucl, lcl, metric_name, config, "up"))
    alerts.extend(_check_trend(ewma_values, dates, ucl, lcl, metric_name, config, "down"))

    return alerts


def detect_double_trend(
    ewma_values: np.ndarray,
    dates: np.ndarray,
    ucl: float,
    lcl: float,
    metric_name: str,
    config: RuleConfig
) -> List[Alert]:
    """
    检测连续 2N 点落在中心线同一侧的告警（Western Electric 规则4）

    Args:
        ewma_values: EWMA 序列
        dates: 日期序列
        ucl: 上控制限
        lcl: 下控制限
        metric_name: 指标名
        config: 规则配置

    Returns:
        List[Alert]: 告警列表
    """
    if not config.double_trend_enabled:
        return []

    alerts = []
    n = config.double_trend_n * 2  # 连续 2N 点
    center = (ucl + lcl) / 2

    for i in range(len(ewma_values) - n + 1):
        window = ewma_values[i:i + n]

        # 检查是否都在中心线同一侧
        if all(v > center for v in window):
            severity = AlertSeverity.INFO
            alerts.append(Alert(
                alert_type=AlertType.DOUBLE_TREND,
                severity=severity,
                metric_name=metric_name,
                date=dates[i + n - 1],
                index=i + n - 1,
                ewma_value=float(np.mean(window)),
                ucl=ucl,
                lcl=lcl,
                message=f"连续 {n} 点 ({dates[i]}~{dates[i + n - 1]}) 落在中心线同一侧（上方），均值={np.mean(window):.4f}"
            ))
        elif all(v < center for v in window):
            severity = AlertSeverity.INFO
            alerts.append(Alert(
                alert_type=AlertType.DOUBLE_TREND,
                severity=severity,
                metric_name=metric_name,
                date=dates[i + n - 1],
                index=i + n - 1,
                ewma_value=float(np.mean(window)),
                ucl=ucl,
                lcl=lcl,
                message=f"连续 {n} 点 ({dates[i]}~{dates[i + n - 1]}) 落在中心线同一侧（下方），均值={np.mean(window):.4f}"
            ))

    return alerts


def apply_rules(
    ewma_values: np.ndarray,
    dates: np.ndarray,
    ucl: float,
    lcl: float,
    metric_name: str,
    config: Optional[RuleConfig] = None
) -> List[Alert]:
    """
    应用所有告警规则

    Args:
        ewma_values: EWMA 序列
        dates: 日期序列
        ucl: 上控制限
        lcl: 下控制限
        metric_name: 指标名
        config: 规则配置，若为 None 则使用默认配置

    Returns:
        List[Alert]: 告警列表，按日期排序
    """
    if config is None:
        config = RuleConfig.default()

    alerts = []

    # POINT_OUTSIDE: 单点超出控制限
    alerts.extend(detect_point_outside(ewma_values, dates, ucl, lcl, metric_name, config))

    # RUN: 连续 N 点同一侧
    alerts.extend(detect_run(ewma_values, dates, ucl, lcl, metric_name, config))

    # TREND: 连续 N 点单调趋向控制限
    alerts.extend(detect_trend(ewma_values, dates, ucl, lcl, metric_name, config))

    # DOUBLE_TREND: 连续 2N 点落在中心线同一侧
    alerts.extend(detect_double_trend(ewma_values, dates, ucl, lcl, metric_name, config))

    # 按日期排序
    alerts.sort(key=lambda a: (str(a.date), a.index))

    return alerts


def deduplicate_alerts(alerts: List[Alert]) -> List[Alert]:
    """
    合并重复告警：同一类型的连续告警只保留最严重的

    Args:
        alerts: 告警列表

    Returns:
        List[Alert]: 去重后的告警列表
    """
    if not alerts:
        return []

    # 按类型和日期分组，保留最严重的
    seen = {}
    for alert in alerts:
        key = (alert.alert_type, alert.index)
        if key not in seen or alert.severity.value > seen[key].severity.value:
            seen[key] = alert

    result = list(seen.values())
    result.sort(key=lambda a: (str(a.date), a.index))
    return result


if __name__ == "__main__":
    # 演示：简单 EWMA 序列告警检测
    ewma_values = np.array([50.5, 51.2, 49.8, 52.0, 53.5, 55.0, 56.3, 57.0])
    dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04", "2024-05", "2024-06", "2024-07", "2024-08"])
    ucl = 55.0
    lcl = 45.0
    metric_name = "测试指标"

    print("EWMA 告警检测演示")
    print(f"EWMA 序列: {ewma_values}")
    print(f"UCL = {ucl}, LCL = {lcl}")
    print()

    config = RuleConfig.default()
    alerts = apply_rules(ewma_values, dates, ucl, lcl, metric_name, config)

    print(f"检测到 {len(alerts)} 个告警:")
    for alert in alerts:
        print(f"  [{alert.severity.value}] {alert.alert_type.value}: {alert.message}")
