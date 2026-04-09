"""
Rules Module - 告警规则类型定义
定义 SPC 告警规则类型和告警数据结构
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Any


class AlertType(Enum):
    """告警规则类型"""
    POINT_OUTSIDE = "POINT_OUTSIDE"  # 单点超出控制限（UCL 或 LCL）
    RUN = "RUN"                       # 连续 N 点同一侧（上方或下方）
    TREND = "TREND"                   # 连续 N 点单调趋向控制限
    DOUBLE_TREND = "DOUBLE_TREND"     # 连续 2N 点落在中心线同一侧（Western Electric 规则4）


class AlertSeverity(Enum):
    """告警严重程度"""
    INFO = "INFO"      # 信息级
    WARN = "WARN"      # 警告级
    CRITICAL = "CRITICAL"  # 严重级


@dataclass(frozen=True)
class Alert:
    """告警数据（不可变数据类）"""
    alert_type: AlertType           # 告警类型
    severity: AlertSeverity         # 严重程度
    metric_name: str                # 指标名
    date: Any                       # 告警日期
    index: int                      # 数据索引（从 0 开始）
    ewma_value: float                # 触发告警的 EWMA 值
    ucl: float                      # 上控制限
    lcl: float                      # 下控制限
    message: str                    # 告警描述信息

    def to_dict(self) -> dict:
        """转换为字典格式，便于 JSON 序列化"""
        return {
            "alert_type": self.alert_type.value,
            "severity": self.severity.value,
            "metric_name": self.metric_name,
            "date": str(self.date),
            "index": self.index,
            "ewma_value": float(self.ewma_value),
            "ucl": float(self.ucl),
            "lcl": float(self.lcl),
            "message": self.message
        }


@dataclass(frozen=True)
class RuleConfig:
    """告警规则配置参数"""
    # POINT_OUTSIDE 规则
    point_outside_enabled: bool = True

    # RUN 规则（连续 N 点同一侧）
    run_enabled: bool = True
    run_n: int = 8  # 默认连续 8 点同一侧

    # TREND 规则（连续 N 点单调趋向控制限）
    trend_enabled: bool = True
    trend_n: int = 6  # 默认连续 6 点单调趋向控制限

    # DOUBLE_TREND 规则（连续 2N 点落在中心线同一侧）
    double_trend_enabled: bool = True
    double_trend_n: int = 4  # 默认连续 8 点（2*4）落在中心线同一侧

    # 严重程度阈值：EWMA 超出 UCL/LCL 多少倍标准差触发 CRITICAL
    critical_std_multiplier: float = 2.0  # 超出 2 倍标准差

    @classmethod
    def default(cls) -> "RuleConfig":
        """返回默认配置"""
        return cls()


def get_severity_for_point(
    ewma_value: float,
    ucl: float,
    lcl: float,
    critical_std_multiplier: float = 2.0
) -> AlertSeverity:
    """
    根据单点超出控制限的程度判断严重程度

    Args:
        ewma_value: EWMA 值
        ucl: 上控制限
        lcl: 下控制限
        critical_std_multiplier: CRITICAL 阈值（标准差倍数）

    Returns:
        AlertSeverity: 严重程度
    """
    center = (ucl + lcl) / 2
    half_range = (ucl - lcl) / 2

    if half_range <= 0:
        return AlertSeverity.INFO

    # 计算偏离程度（标准差倍数）
    deviation = abs(ewma_value - center) / half_range

    if deviation >= critical_std_multiplier:
        return AlertSeverity.CRITICAL
    elif deviation >= 1.0:
        return AlertSeverity.WARN
    else:
        return AlertSeverity.INFO
