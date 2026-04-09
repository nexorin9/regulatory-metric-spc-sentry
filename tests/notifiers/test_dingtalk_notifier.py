"""
Tests for DingTalk Notifier
"""

import pytest
from src.python.notifiers.dingtalk_notifier import DingTalkNotifier
from src.python.notifiers.base import NotificationConfig


def create_sample_alerts():
    """创建测试用告警列表"""
    return [
        {
            "alert_type": "POINT_OUTSIDE",
            "severity": "CRITICAL",
            "metric_name": "剖宫产率",
            "date": "2024-03-01",
            "index": 60,
            "ewma_value": 48.5,
            "ucl": 45.0,
            "lcl": 35.0,
            "message": "EWMA值超出上控制限"
        },
        {
            "alert_type": "RUN",
            "severity": "WARN",
            "metric_name": "剖宫产率",
            "date": "2024-04-01",
            "index": 61,
            "ewma_value": 44.8,
            "ucl": 45.0,
            "lcl": 35.0,
            "message": "连续8点位于中心线同一侧"
        },
    ]


class TestDingTalkNotifier:
    """DingTalkNotifier 测试类"""

    def test_notifier_disabled(self):
        """测试通知器未启用时的情况"""
        config = NotificationConfig(enabled=False)
        notifier = DingTalkNotifier(config)
        result = notifier.send(create_sample_alerts(), "剖宫产率")
        assert result.success is False
        assert "未启用" in result.error_message

    def test_dry_run_mode(self):
        """测试 dry_run 模式"""
        config = NotificationConfig(enabled=True, dry_run=True)
        notifier = DingTalkNotifier(
            config,
            webhook_url="https://oapi.dingtalk.com/robot/send?access_token=fake_token",
            secret="fake_secret"
        )
        result = notifier.send(create_sample_alerts(), "剖宫产率")
        assert result.success is True
        assert result.sent_count == 1

    def test_no_webhook_url(self):
        """测试未配置 Webhook URL 时的情况"""
        config = NotificationConfig(enabled=True, dry_run=False)
        notifier = DingTalkNotifier(config)
        result = notifier.send(create_sample_alerts(), "剖宫产率")
        assert result.success is False
        assert "Webhook" in result.error_message

    def test_filter_by_severity_warn(self):
        """测试按严重程度过滤 - WARN"""
        config = NotificationConfig(enabled=True, dry_run=True, min_severity="WARN")
        notifier = DingTalkNotifier(config)
        alerts = create_sample_alerts()
        filtered = notifier._filter_by_severity(alerts, "WARN")
        assert len(filtered) == 2

    def test_filter_by_severity_critical(self):
        """测试按严重程度过滤 - CRITICAL"""
        config = NotificationConfig(enabled=True, dry_run=True, min_severity="CRITICAL")
        notifier = DingTalkNotifier(config)
        alerts = create_sample_alerts()
        filtered = notifier._filter_by_severity(alerts, "CRITICAL")
        assert len(filtered) == 1
        assert filtered[0]["severity"] == "CRITICAL"

    def test_format_alerts_text(self):
        """测试告警文本格式化"""
        config = NotificationConfig(enabled=True)
        notifier = DingTalkNotifier(config)
        text = notifier._format_alerts_text(create_sample_alerts(), "剖宫产率")
        assert "剖宫产率" in text
        assert "CRITICAL" in text
        assert "WARN" in text

    def test_build_markdown_content(self):
        """测试 Markdown 内容构建"""
        config = NotificationConfig(enabled=True)
        notifier = DingTalkNotifier(config)
        content = notifier._build_markdown_content(create_sample_alerts(), "剖宫产率")
        assert "剖宫产率" in content
        assert "CRITICAL" in content
        assert "WARN" in content
        assert "|" in content  # 表格格式

    def test_all_alerts_filtered_out(self):
        """测试所有告警被过滤掉的情况"""
        config = NotificationConfig(enabled=True, dry_run=True, min_severity="CRITICAL")
        notifier = DingTalkNotifier(config)
        info_only_alerts = [{"alert_type": "INFO", "severity": "INFO", "metric_name": "x",
                             "date": "2024-01", "index": 0, "ewma_value": 40.0,
                             "ucl": 45.0, "lcl": 35.0, "message": "test"}]
        result = notifier.send(info_only_alerts, "test_metric")
        assert result.success is True
        assert result.sent_count == 0

    def test_at_mobiles(self):
        """测试 @ 功能"""
        config = NotificationConfig(enabled=True, dry_run=True)
        notifier = DingTalkNotifier(
            config,
            webhook_url="https://oapi.dingtalk.com/robot/send?access_token=fake",
            at_mobiles=["13800138000", "13900139000"]
        )
        result = notifier.send(create_sample_alerts(), "剖宫产率")
        assert result.success is True
