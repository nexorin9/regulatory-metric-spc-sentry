"""
Tests for Email Notifier
"""

import pytest
from src.python.notifiers.email_notifier import EmailNotifier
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
        {
            "alert_type": "TREND",
            "severity": "INFO",
            "metric_name": "剖宫产率",
            "date": "2024-05-01",
            "index": 62,
            "ewma_value": 44.3,
            "ucl": 45.0,
            "lcl": 35.0,
            "message": "连续6点单调趋向控制限"
        }
    ]


class TestEmailNotifier:
    """EmailNotifier 测试类"""

    def test_notifier_disabled(self):
        """测试通知器未启用时的情况"""
        config = NotificationConfig(enabled=False)
        notifier = EmailNotifier(config)
        result = notifier.send(create_sample_alerts(), "剖宫产率")
        assert result.success is False
        assert "未启用" in result.error_message

    def test_dry_run_mode(self):
        """测试 dry_run 模式"""
        config = NotificationConfig(enabled=True, dry_run=True)
        notifier = EmailNotifier(
            config,
            smtp_host="smtp.gmail.com",
            smtp_port=465,
            username="test@gmail.com",
            password="testpassword",
            to_addrs=["recipient@example.com"]
        )
        result = notifier.send(create_sample_alerts(), "剖宫产率")
        assert result.success is True
        assert result.sent_count == 1

    def test_no_recipients_configured(self):
        """测试未配置收件人时的情况"""
        config = NotificationConfig(enabled=True, dry_run=False)
        notifier = EmailNotifier(
            config,
            smtp_host="smtp.gmail.com",
            smtp_port=465,
            username="test@gmail.com",
            password="testpassword",
            to_addrs=[]
        )
        result = notifier.send(create_sample_alerts(), "剖宫产率")
        assert result.success is False
        assert "收件人" in result.error_message

    def test_no_smtp_credentials(self):
        """测试未配置 SMTP 凭据时的情况"""
        config = NotificationConfig(enabled=True, dry_run=False)
        notifier = EmailNotifier(
            config,
            to_addrs=["recipient@example.com"]
        )
        result = notifier.send(create_sample_alerts(), "剖宫产率")
        assert result.success is False
        assert "用户名" in result.error_message or "密码" in result.error_message

    def test_filter_by_severity_critical(self):
        """测试按严重程度过滤 - CRITICAL"""
        config = NotificationConfig(enabled=True, dry_run=True, min_severity="CRITICAL")
        notifier = EmailNotifier(config, to_addrs=["test@example.com"])
        alerts = create_sample_alerts()
        filtered = notifier._filter_by_severity(alerts, "CRITICAL")
        assert len(filtered) == 1
        assert filtered[0]["severity"] == "CRITICAL"

    def test_filter_by_severity_warn(self):
        """测试按严重程度过滤 - WARN"""
        config = NotificationConfig(enabled=True, dry_run=True, min_severity="WARN")
        notifier = EmailNotifier(config, to_addrs=["test@example.com"])
        alerts = create_sample_alerts()
        filtered = notifier._filter_by_severity(alerts, "WARN")
        assert len(filtered) == 2
        assert all(a["severity"] in ["CRITICAL", "WARN"] for a in filtered)

    def test_format_alerts_text(self):
        """测试告警文本格式化"""
        config = NotificationConfig(enabled=True)
        notifier = EmailNotifier(config)
        text = notifier._format_alerts_text(create_sample_alerts(), "剖宫产率")
        assert "剖宫产率" in text
        assert "CRITICAL" in text
        assert "WARN" in text
        assert "EWMA" in text

    def test_build_html_content(self):
        """测试 HTML 内容构建"""
        config = NotificationConfig(enabled=True)
        notifier = EmailNotifier(config)
        html = notifier._build_html_content(create_sample_alerts(), "剖宫产率")
        assert "剖宫产率" in html
        assert "SPC 告警通知" in html
        assert "CRITICAL" in html
        assert "table" in html.lower()

    def test_all_alerts_filtered_out(self):
        """测试所有告警被过滤掉的情况"""
        config = NotificationConfig(enabled=True, dry_run=True, min_severity="CRITICAL")
        notifier = EmailNotifier(config, to_addrs=["test@example.com"])
        # 只保留 INFO 级别
        info_only_alerts = [{"alert_type": "INFO", "severity": "INFO", "metric_name": "x",
                             "date": "2024-01", "index": 0, "ewma_value": 40.0,
                             "ucl": 45.0, "lcl": 35.0, "message": "test"}]
        result = notifier.send(info_only_alerts, "test_metric")
        # INFO 被 CRITICAL 过滤掉，所以 sent_count 为 0 但仍算成功
        assert result.success is True
        assert result.sent_count == 0
