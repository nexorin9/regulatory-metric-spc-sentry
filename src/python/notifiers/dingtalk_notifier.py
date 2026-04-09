"""
DingTalk Notifier - 钉钉 Webhook 推送通知器
通过钉钉群机器人的 Webhook 发送告警
"""

import json
import urllib.request
import urllib.error
from typing import List, Dict, Any, Optional

from .base import BaseNotifier, NotificationConfig, NotificationResult


class DingTalkNotifier(BaseNotifier):
    """钉钉通知器"""

    def __init__(
        self,
        config: NotificationConfig,
        webhook_url: str = "",
        secret: str = "",
        at_mobiles: Optional[List[str]] = None,
    ):
        """
        初始化钉钉通知器

        Args:
            config: 通知配置
            webhook_url: 钉钉群机器人的 Webhook 地址
            secret: 签名密钥（安全模式需要，机器人设置页面获取）
            at_mobiles: @所有人的手机号列表（可选）
        """
        super().__init__(config)
        self.webhook_url = webhook_url
        self.secret = secret
        self.at_mobiles = at_mobiles or []

    def send(self, alerts: List[Dict[str, Any]], metric_name: str) -> NotificationResult:
        """
        发送钉钉消息

        Args:
            alerts: 告警列表
            metric_name: 指标名称

        Returns:
            NotificationResult: 发送结果
        """
        if not self.config.enabled:
            return self._create_result(False, error_message="钉钉通知未启用（enabled=False）")

        if self._dry_run:
            filtered = self._filter_by_severity(alerts, self.config.min_severity)
            if not filtered:
                print(f"[DingTalk Notifier - DRY RUN] 无需要通知的告警（等级 >= {self.config.min_severity}）")
                return self._create_result(True, sent_count=0)
            text = self._format_alerts_text(filtered, metric_name)
            print(f"[DingTalk Notifier - DRY RUN] 模拟发送钉钉消息:")
            print(f"  Webhook: {self.webhook_url[:50]}..." if self.webhook_url else "  Webhook: (未配置)")
            print(f"  内容: {text[:200]}...")
            return self._create_result(True, sent_count=1)

        if not self.webhook_url:
            return self._create_result(False, error_message="未配置钉钉 Webhook 地址（webhook_url）")

        # 过滤告警
        filtered = self._filter_by_severity(alerts, self.config.min_severity)
        if not filtered:
            return self._create_result(True, sent_count=0)

        # 构建钉钉消息
        content = self._build_markdown_content(filtered, metric_name)
        message = {
            "msgtype": "markdown",
            "markdown": {
                "title": f"SPC 告警 - {metric_name}",
                "text": content
            }
        }

        # 添加 @ 功能（可选）
        if self.at_mobiles:
            message["at"] = {
                "atMobiles": self.at_mobiles,
                "isAtAll": False
            }

        # 签名模式
        if self.secret:
            try:
                import hmac
                import hashlib
                import base64
                import time
                import urllib.parse

                timestamp = str(round(time.time() * 1000))
                secret_enc = self.secret.encode("utf-8")
                string_to_sign = f"{timestamp}\n{self.secret}"
                string_to_sign_enc = string_to_sign.encode("utf-8")
                hmac_code = hmac.new(secret_enc, string_to_sign_enc, digestmod=hashlib.sha256).digest()
                sign = base64.b64encode(hmac_code).decode("utf-8")
                sign = urllib.parse.quote_plus(sign)

                url_with_sign = f"{self.webhook_url}&timestamp={timestamp}&sign={sign}"
                self._send_request(url_with_sign, message)
            except Exception as e:
                return self._create_result(False, error_message=f"钉钉签名生成失败: {str(e)}")
        else:
            result = self._send_request(self.webhook_url, message)
            return result

        return self._create_result(True, sent_count=1)

    def _send_request(self, url: str, message: dict) -> NotificationResult:
        """
        发送 HTTP 请求到钉钉

        Args:
            url: Webhook URL
            message: 消息体

        Returns:
            NotificationResult: 发送结果
        """
        try:
            data = json.dumps(message).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=data,
                headers={"Content-Type": "application/json"}
            )

            with urllib.request.urlopen(req, timeout=10) as response:
                result = json.loads(response.read().decode("utf-8"))

                if result.get("errcode") == 0:
                    return self._create_result(True, sent_count=1)
                else:
                    return self._create_result(
                        False,
                        error_message=f"钉钉返回错误: {result.get('errmsg', '未知错误')}"
                    )

        except urllib.error.HTTPError as e:
            return self._create_result(False, error_message=f"HTTP 错误: {e.code}")
        except urllib.error.URLError as e:
            return self._create_result(False, error_message=f"网络错误: {str(e.reason)}")
        except Exception as e:
            return self._create_result(False, error_message=f"发送失败: {str(e)}")

    def _build_markdown_content(self, alerts: List[Dict[str, Any]], metric_name: str) -> str:
        """
        构建 Markdown 格式的钉钉消息内容

        Args:
            alerts: 告警列表
            metric_name: 指标名称

        Returns:
            str: Markdown 内容
        """
        critical_count = sum(1 for a in alerts if a.get("severity") == "CRITICAL")
        warn_count = sum(1 for a in alerts if a.get("severity") == "WARN")
        info_count = sum(1 for a in alerts if a.get("severity") == "INFO")

        # 标题和统计
        lines = [
            f"## SPC 告警通知 - {metric_name}",
            "",
            "### 告警统计",
            f"- 🔴 CRITICAL: {critical_count}",
            f"- 🟡 WARN: {warn_count}",
            f"- 🔵 INFO: {info_count}",
            "",
            "---",
            "",
            "### 告警详情",
            "",
            "| 等级 | 日期 | EWMA | UCL | LCL | 类型 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]

        for alert in alerts[:15]:
            severity = alert.get("severity", "INFO")
            date = alert.get("date", "N/A")
            ewma = alert.get("ewma_value", 0)
            ucl = alert.get("ucl", 0)
            lcl = alert.get("lcl", 0)
            alert_type = alert.get("alert_type", "UNKNOWN")

            emoji = {"CRITICAL": "🔴", "WARN": "🟡", "INFO": "🔵"}.get(severity, "⚪")
            lines.append(
                f"| {emoji} {severity} | {date} | {ewma:.4f} | {ucl:.4f} | {lcl:.4f} | {alert_type} |"
            )

        if len(alerts) > 15:
            lines.append(f"\n*... 还有 {len(alerts) - 15} 条告警*")

        lines.append("")
        lines.append("---")
        lines.append(f"*发送时间: {self._get_timestamp()}*")
        lines.append("*由 regulatory-metric-spc-sentry 自动发送*")

        return "\n".join(lines)

    def _get_timestamp(self) -> str:
        from datetime import datetime
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
