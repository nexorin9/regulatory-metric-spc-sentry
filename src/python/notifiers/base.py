"""
Base Notifier - 通知器基类
定义通知器的通用接口和数据结构
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import datetime


@dataclass
class NotificationResult:
    """通知发送结果"""
    success: bool                          # 是否发送成功
    sent_count: int = 0                    # 成功发送数量
    failed_count: int = 0                 # 失败数量
    error_message: Optional[str] = None   # 错误信息（失败时）
    timestamp: str = ""                    # 发送时间

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()


@dataclass
class NotificationConfig:
    """通知配置基类"""
    enabled: bool = False                  # 是否启用
    dry_run: bool = False                 # 测试模式（不实际发送）
    min_severity: str = "CRITICAL"        # 最小告警等级（CRITICAL/WARN/INFO）


class BaseNotifier(ABC):
    """通知器抽象基类"""

    def __init__(self, config: NotificationConfig, **kwargs):
        """
        初始化通知器

        Args:
            config: 通知配置
            **kwargs: 子类特定参数
        """
        self.config = config
        self._dry_run = config.dry_run

    @abstractmethod
    def send(self, alerts: List[Dict[str, Any]], metric_name: str) -> NotificationResult:
        """
        发送告警通知

        Args:
            alerts: 告警列表（每条告警为 dict，来自 Alert.to_dict()）
            metric_name: 指标名称

        Returns:
            NotificationResult: 发送结果
        """
        pass

    def _filter_by_severity(
        self,
        alerts: List[Dict[str, Any]],
        min_severity: str
    ) -> List[Dict[str, Any]]:
        """
        按严重程度过滤告警

        Args:
            alerts: 告警列表
            min_severity: 最小告警等级

        Returns:
            List[Dict[str, Any]]: 过滤后的告警列表
        """
        severity_order = {"CRITICAL": 0, "WARN": 1, "INFO": 2}
        min_level = severity_order.get(min_severity, 0)
        return [
            a for a in alerts
            if severity_order.get(a.get("severity", "INFO"), 2) <= min_level
        ]

    def _format_alerts_text(
        self,
        alerts: List[Dict[str, Any]],
        metric_name: str,
        max_display: int = 20
    ) -> str:
        """
        格式化告警为文本（用于邮件/钉钉内容）

        Args:
            alerts: 告警列表
            metric_name: 指标名称
            max_display: 最多显示条数

        Returns:
            str: 格式化文本
        """
        if not alerts:
            return f"指标「{metric_name}」无需要通知的告警。"

        lines = [f"**指标：{metric_name}**"]
        lines.append(f"共 {len(alerts)} 条告警（显示前 {min(max_display, len(alerts))} 条）：\n")

        severity_emoji = {"CRITICAL": "🔴", "WARN": "🟡", "INFO": "🔵"}

        for i, alert in enumerate(alerts[:max_display]):
            emoji = severity_emoji.get(alert.get("severity", "INFO"), "⚪")
            alert_type = alert.get("alert_type", "UNKNOWN")
            severity = alert.get("severity", "INFO")
            date = alert.get("date", "N/A")
            ewma = alert.get("ewma_value", 0)
            ucl = alert.get("ucl", 0)
            lcl = alert.get("lcl", 0)
            message = alert.get("message", "")

            lines.append(
                f"{emoji} **[{severity}]** {date} | EWMA={ewma:.4f} "
                f"(UCL={ucl:.4f}, LCL={lcl:.4f})"
            )
            lines.append(f"   类型：{alert_type}，{message}")

        if len(alerts) > max_display:
            lines.append(f"\n... 还有 {len(alerts) - max_display} 条告警")

        # 统计
        critical_count = sum(1 for a in alerts if a.get("severity") == "CRITICAL")
        warn_count = sum(1 for a in alerts if a.get("severity") == "WARN")
        info_count = sum(1 for a in alerts if a.get("severity") == "INFO")

        lines.append(f"\n📊 统计：🔴 CRITICAL {critical_count} | 🟡 WARN {warn_count} | 🔵 INFO {info_count}")

        return "\n".join(lines)

    def _create_result(
        self,
        success: bool,
        sent_count: int = 0,
        error_message: Optional[str] = None
    ) -> NotificationResult:
        """
        创建通知结果

        Args:
            success: 是否成功
            sent_count: 发送数量
            error_message: 错误信息

        Returns:
            NotificationResult: 结果对象
        """
        return NotificationResult(
            success=success,
            sent_count=sent_count,
            failed_count=0 if success else 1,
            error_message=error_message,
            timestamp=datetime.now().isoformat()
        )
