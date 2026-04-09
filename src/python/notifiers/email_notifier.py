"""
Email Notifier - 邮件推送通知器
通过 SMTP 发送告警邮件
"""

import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import List, Dict, Any, Optional

from .base import BaseNotifier, NotificationConfig, NotificationResult


class EmailNotifier(BaseNotifier):
    """邮件通知器"""

    def __init__(
        self,
        config: NotificationConfig,
        smtp_host: str = "smtp.gmail.com",
        smtp_port: int = 465,
        username: str = "",
        password: str = "",
        from_addr: str = "",
        to_addrs: Optional[List[str]] = None,
        use_tls: bool = True,
        use_ssl: bool = True,
    ):
        """
        初始化邮件通知器

        Args:
            config: 通知配置
            smtp_host: SMTP 服务器地址
            smtp_port: SMTP 端口（默认 465 for SSL，587 for TLS）
            username: SMTP 用户名
            password: SMTP 密码或 App Password
            from_addr: 发件人地址
            to_addrs: 收件人地址列表
            use_tls: 是否使用 STARTTLS
            use_ssl: 是否使用 SSL
        """
        super().__init__(config)
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.username = username
        self.password = password
        self.from_addr = from_addr or username
        self.to_addrs = to_addrs or []
        self.use_tls = use_tls
        self.use_ssl = use_ssl

    def send(self, alerts: List[Dict[str, Any]], metric_name: str) -> NotificationResult:
        """
        发送告警邮件

        Args:
            alerts: 告警列表
            metric_name: 指标名称

        Returns:
            NotificationResult: 发送结果
        """
        if not self.config.enabled:
            return self._create_result(False, error_message="邮件通知未启用（enabled=False）")

        if self._dry_run:
            filtered = self._filter_by_severity(alerts, self.config.min_severity)
            if not filtered:
                print(f"[Email Notifier - DRY RUN] 无需要通知的告警（等级 >= {self.config.min_severity}）")
                return self._create_result(True, sent_count=0)
            text = self._format_alerts_text(filtered, metric_name)
            print(f"[Email Notifier - DRY RUN] 模拟发送邮件:")
            print(f"  收件人: {self.to_addrs}")
            print(f"  主题: SPC 告警通知 - {metric_name}")
            print(f"  内容: {text[:200]}...")
            return self._create_result(True, sent_count=1)

        if not self.to_addrs:
            return self._create_result(False, error_message="未配置收件人地址（to_addrs）")

        if not self.username or not self.password:
            return self._create_result(False, error_message="未配置 SMTP 用户名或密码")

        # 过滤告警
        filtered = self._filter_by_severity(alerts, self.config.min_severity)
        if not filtered:
            return self._create_result(True, sent_count=0)

        # 构建邮件内容
        text_content = self._format_alerts_text(filtered, metric_name)
        html_content = self._build_html_content(filtered, metric_name)

        # 构建邮件
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"SPC 告警通知 - {metric_name}"
        msg["From"] = self.from_addr
        msg["To"] = ", ".join(self.to_addrs)

        # 添加纯文本和 HTML 版本
        msg.attach(MIMEText(text_content, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))

        # 发送邮件
        try:
            if self.use_ssl:
                context = ssl.create_default_context()
                with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, context=context) as server:
                    server.login(self.username, self.password)
                    server.sendmail(self.from_addr, self.to_addrs, msg.as_string())
            elif self.use_tls:
                with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                    server.starttls(context=ssl.create_default_context())
                    server.login(self.username, self.password)
                    server.sendmail(self.from_addr, self.to_addrs, msg.as_string())
            else:
                with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                    server.login(self.username, self.password)
                    server.sendmail(self.from_addr, self.to_addrs, msg.as_string())

            return self._create_result(True, sent_count=len(self.to_addrs))

        except smtplib.SMTPAuthenticationError:
            return self._create_result(False, error_message="SMTP 认证失败，请检查用户名和密码")
        except smtplib.SMTPRecipientsRefused:
            return self._create_result(False, error_message="收件人地址被拒绝")
        except smtplib.SMTPException as e:
            return self._create_result(False, error_message=f"SMTP 错误: {str(e)}")
        except Exception as e:
            return self._create_result(False, error_message=f"邮件发送失败: {str(e)}")

    def _build_html_content(self, alerts: List[Dict[str, Any]], metric_name: str) -> str:
        """
        构建 HTML 邮件内容

        Args:
            alerts: 告警列表
            metric_name: 指标名称

        Returns:
            str: HTML 内容
        """
        critical_count = sum(1 for a in alerts if a.get("severity") == "CRITICAL")
        warn_count = sum(1 for a in alerts if a.get("severity") == "WARN")
        info_count = sum(1 for a in alerts if a.get("severity") == "INFO")

        rows = []
        severity_colors = {"CRITICAL": "#dc3545", "WARN": "#ffc107", "INFO": "#17a2b8"}

        for alert in alerts[:20]:
            color = severity_colors.get(alert.get("severity", "INFO"), "#6c757d")
            rows.append(f"""
            <tr style="color: {color};">
                <td><strong>{alert.get('severity', 'INFO')}</strong></td>
                <td>{alert.get('date', 'N/A')}</td>
                <td>{alert.get('ewma_value', 0):.4f}</td>
                <td>{alert.get('ucl', 0):.4f}</td>
                <td>{alert.get('lcl', 0):.4f}</td>
                <td>{alert.get('alert_type', 'UNKNOWN')}</td>
                <td>{alert.get('message', '')}</td>
            </tr>
            """)

        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                h2 {{ color: #333; }}
                .summary {{ background: #f8f9fa; padding: 15px; border-radius: 5px; margin-bottom: 20px; }}
                table {{ border-collapse: collapse; width: 100%; }}
                th {{ background: #007bff; color: white; padding: 10px; text-align: left; }}
                td {{ padding: 8px; border-bottom: 1px solid #ddd; }}
                .critical {{ color: #dc3545; font-weight: bold; }}
                .warn {{ color: #ffc107; }}
                .info {{ color: #17a2b8; }}
                .footer {{ margin-top: 20px; color: #666; font-size: 12px; }}
            </style>
        </head>
        <body>
            <h2>SPC 告警通知 - {metric_name}</h2>

            <div class="summary">
                <h3>告警统计</h3>
                <p>
                    <span class="critical">🔴 CRITICAL: {critical_count}</span> |
                    <span class="warn">🟡 WARN: {warn_count}</span> |
                    <span class="info">🔵 INFO: {info_count}</span>
                </p>
                <p>共 {len(alerts)} 条告警（显示前 {min(20, len(alerts))} 条）</p>
            </div>

            <h3>告警详情</h3>
            <table>
                <thead>
                    <tr>
                        <th>等级</th>
                        <th>日期</th>
                        <th>EWMA</th>
                        <th>UCL</th>
                        <th>LCL</th>
                        <th>类型</th>
                        <th>描述</th>
                    </tr>
                </thead>
                <tbody>
                    {''.join(rows)}
                </tbody>
            </table>

            {f'<p><em>... 还有 {len(alerts) - 20} 条告警</em></p>' if len(alerts) > 20 else ''}

            <div class="footer">
                <p>此邮件由 regulatory-metric-spc-sentry 自动发送</p>
                <p>发送时间: {self._get_timestamp()}</p>
            </div>
        </body>
        </html>
        """
        return html

    def _get_timestamp(self) -> str:
        from datetime import datetime
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
