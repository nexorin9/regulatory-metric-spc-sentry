"""
Test CLI Output Module - CLI 彩色输出模块测试
"""

import sys
import io
from contextlib import redirect_stdout
from pathlib import Path
from datetime import datetime

import pytest
import numpy as np
import pandas as pd

# 添加 src/python 到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))

from src.python.reporting.cli_output import (
    Colors,
    OutputMode,
    CLIOutput,
    _get_severity_color,
    _get_severity_label,
    _format_date,
    _should_show_alert,
    print_alert,
    print_metric_summary,
    print_overall_summary,
    generate_cli_output,
)
from src.python.spc.rules import Alert, AlertType, AlertSeverity
from src.python.spc.spc_engine import run_spc


class TestGetSeverityColor:
    """测试 _get_severity_color 函数"""

    def test_critical_returns_red_bold(self):
        color = _get_severity_color(AlertSeverity.CRITICAL)
        assert Colors.RED in color
        assert Colors.BOLD in color

    def test_warn_returns_yellow(self):
        color = _get_severity_color(AlertSeverity.WARN)
        assert Colors.YELLOW in color

    def test_info_returns_blue(self):
        color = _get_severity_color(AlertSeverity.INFO)
        assert Colors.BLUE in color


class TestGetSeverityLabel:
    """测试 _get_severity_label 函数"""

    def test_critical_returns_critical(self):
        assert _get_severity_label(AlertSeverity.CRITICAL) == "CRITICAL"

    def test_warn_returns_warn(self):
        assert _get_severity_label(AlertSeverity.WARN) == "WARN"

    def test_info_returns_info(self):
        assert _get_severity_label(AlertSeverity.INFO) == "INFO"


class TestFormatDate:
    """测试 _format_date 函数"""

    def test_iso_format_extracts_date(self):
        date_str = _format_date("2023-05-15T10:30:00")
        assert date_str == "2023-05-15"

    def test_date_with_space(self):
        date_str = _format_date("2023-05-15 10:30:00")
        assert date_str == "2023-05-15"

    def test_simple_date(self):
        date_str = _format_date("2023-05-15")
        assert date_str == "2023-05-15"

    def test_timestamp_string(self):
        date_str = _format_date("2023-05-15")
        assert date_str == "2023-05-15"


class TestShouldShowAlert:
    """测试 _should_show_alert 函数"""

    def test_concise_mode_shows_only_critical(self):
        critical_alert = Alert(
            alert_type=AlertType.POINT_OUTSIDE,
            severity=AlertSeverity.CRITICAL,
            metric_name="测试",
            date="2023-01-01",
            index=0,
            ewma_value=70.0,
            ucl=60.0,
            lcl=40.0,
            message="超出控制限"
        )
        warn_alert = Alert(
            alert_type=AlertType.POINT_OUTSIDE,
            severity=AlertSeverity.WARN,
            metric_name="测试",
            date="2023-01-01",
            index=0,
            ewma_value=58.0,
            ucl=60.0,
            lcl=40.0,
            message="接近控制限"
        )

        assert _should_show_alert(critical_alert, OutputMode.CONCISE) is True
        assert _should_show_alert(warn_alert, OutputMode.CONCISE) is False

    def test_normal_mode_shows_warn_and_above(self):
        critical_alert = Alert(
            alert_type=AlertType.POINT_OUTSIDE,
            severity=AlertSeverity.CRITICAL,
            metric_name="测试",
            date="2023-01-01",
            index=0,
            ewma_value=70.0,
            ucl=60.0,
            lcl=40.0,
            message="超出控制限"
        )
        warn_alert = Alert(
            alert_type=AlertType.POINT_OUTSIDE,
            severity=AlertSeverity.WARN,
            metric_name="测试",
            date="2023-01-01",
            index=0,
            ewma_value=58.0,
            ucl=60.0,
            lcl=40.0,
            message="接近控制限"
        )
        info_alert = Alert(
            alert_type=AlertType.POINT_OUTSIDE,
            severity=AlertSeverity.INFO,
            metric_name="测试",
            date="2023-01-01",
            index=0,
            ewma_value=55.0,
            ucl=60.0,
            lcl=40.0,
            message="轻微偏离"
        )

        assert _should_show_alert(critical_alert, OutputMode.NORMAL) is True
        assert _should_show_alert(warn_alert, OutputMode.NORMAL) is True
        assert _should_show_alert(info_alert, OutputMode.NORMAL) is False

    def test_detailed_mode_shows_all(self):
        for severity in [AlertSeverity.CRITICAL, AlertSeverity.WARN, AlertSeverity.INFO]:
            alert = Alert(
                alert_type=AlertType.POINT_OUTSIDE,
                severity=severity,
                metric_name="测试",
                date="2023-01-01",
                index=0,
                ewma_value=50.0,
                ucl=60.0,
                lcl=40.0,
                message="测试"
            )
            assert _should_show_alert(alert, OutputMode.DETAILED) is True


class TestPrintAlert:
    """测试 print_alert 函数"""

    def test_print_alert_with_color(self):
        alert = Alert(
            alert_type=AlertType.POINT_OUTSIDE,
            severity=AlertSeverity.CRITICAL,
            metric_name="剖宫产率",
            date="2023-05-15",
            index=10,
            ewma_value=65.32,
            ucl=60.0,
            lcl=40.0,
            message="EWMA 超出 UCL"
        )

        # 捕获输出
        f = io.StringIO()
        with redirect_stdout(f):
            print_alert(alert, use_color=True)

        output = f.getvalue()
        assert "剖宫产率" in output
        assert "CRITICAL" in output
        assert "2023-05-15" in output
        assert "65.3200" in output
        assert "60.0000" in output
        assert "40.0000" in output

    def test_print_alert_without_color(self):
        alert = Alert(
            alert_type=AlertType.POINT_OUTSIDE,
            severity=AlertSeverity.WARN,
            metric_name="抗菌药物使用强度",
            date="2023-06-01",
            index=15,
            ewma_value=55.5,
            ucl=60.0,
            lcl=40.0,
            message="接近控制限"
        )

        f = io.StringIO()
        with redirect_stdout(f):
            print_alert(alert, use_color=False)

        output = f.getvalue()
        assert "抗菌药物使用强度" in output
        assert "WARN" in output
        assert "55.5000" in output


class TestGenerateCliOutput:
    """测试 generate_cli_output 函数"""

    @pytest.fixture
    def sample_spc_result(self):
        """创建模拟 SPC 结果用于测试"""
        np.random.seed(42)
        dates = pd.date_range("2023-01-01", periods=24, freq="MS")
        values = np.random.normal(50.0, 5.0, 24).tolist()

        # 添加异常点
        values[20] = 75.0
        values[10] = 35.0

        df = pd.DataFrame({
            "metric_name": "测试指标",
            "date": dates,
            "value": values
        })

        return run_spc(df)

    def test_generate_cli_output_with_color(self, sample_spc_result):
        """测试带颜色的输出"""
        f = io.StringIO()
        with redirect_stdout(f):
            generate_cli_output(
                sample_spc_result,
                mode=OutputMode.DETAILED,
                use_color=True,
                show_summary=True,
                show_metric_headers=True
            )

        output = f.getvalue()
        # 检查总体摘要存在
        assert "SPC 分析摘要" in output or "SPC" in output
        assert "指标总数" in output
        # 检查告警存在
        assert "告警" in output

    def test_generate_cli_output_without_color(self, sample_spc_result):
        """测试不带颜色的输出"""
        f = io.StringIO()
        with redirect_stdout(f):
            generate_cli_output(
                sample_spc_result,
                mode=OutputMode.NORMAL,
                use_color=False,
                show_summary=True,
                show_metric_headers=True
            )

        output = f.getvalue()
        assert len(output) > 0
        # 无颜色代码时不应有 ANSI 转义序列
        assert "\033[" not in output

    def test_concise_mode_only_critical(self, sample_spc_result):
        """测试简洁模式只显示 CRITICAL"""
        f = io.StringIO()
        with redirect_stdout(f):
            generate_cli_output(
                sample_spc_result,
                mode=OutputMode.CONCISE,
                use_color=True,
                show_summary=True,
                show_metric_headers=True
            )

        output = f.getvalue()
        # 只有 CRITICAL 告警（如果有的话）
        lines = output.split("\n")
        warn_lines = [l for l in lines if "[WARN]" in l]
        critical_lines = [l for l in lines if "[CRITICAL]" in l]

        # 简洁模式下不应有 WARN 行
        assert len(warn_lines) == 0

    def test_detailed_mode_shows_all(self, sample_spc_result):
        """测试详细模式显示所有告警"""
        f = io.StringIO()
        with redirect_stdout(f):
            generate_cli_output(
                sample_spc_result,
                mode=OutputMode.DETAILED,
                use_color=True,
                show_summary=True,
                show_metric_headers=True
            )

        output = f.getvalue()
        assert "INFO" in output or "WARN" in output or "CRITICAL" in output


class TestCLIOutputClass:
    """测试 CLIOutput 类"""

    def test_cli_output_init_with_string_mode(self):
        """测试字符串模式初始化"""
        cli = CLIOutput(mode="concise")
        assert cli.mode == OutputMode.CONCISE

        cli = CLIOutput(mode="normal")
        assert cli.mode == OutputMode.NORMAL

        cli = CLIOutput(mode="detailed")
        assert cli.mode == OutputMode.DETAILED

    def test_cli_output_init_with_enum_mode(self):
        """测试枚举模式初始化"""
        cli = CLIOutput(mode=OutputMode.CONCISE)
        assert cli.mode == OutputMode.CONCISE

    def test_cli_output_print(self):
        """测试 print 方法"""
        np.random.seed(42)
        dates = pd.date_range("2023-01-01", periods=12, freq="MS")
        values = np.random.normal(50.0, 5.0, 12).tolist()
        values[8] = 70.0  # 异常点

        df = pd.DataFrame({
            "metric_name": "测试",
            "date": dates,
            "value": values
        })

        result = run_spc(df)

        cli = CLIOutput(mode="normal", use_color=False)
        f = io.StringIO()
        with redirect_stdout(f):
            cli.print(result)

        output = f.getvalue()
        assert len(output) > 0


class TestCLIOutputIntegration:
    """CLI 输出的集成测试"""

    def test_with_real_sample_data(self):
        """使用真实样本数据测试"""
        # 尝试加载样本数据
        sample_files = [
            Path(__file__).parent.parent / "data" / "samples" / "cesarean_section_rate.csv",
            Path(__file__).parent.parent / "data" / "samples" / "剖宫产率.csv",
        ]

        for sample_file in sample_files:
            if sample_file.exists():
                df = pd.read_csv(sample_file)
                result = run_spc(df)

                f = io.StringIO()
                with redirect_stdout(f):
                    generate_cli_output(result, mode="normal", use_color=False)

                output = f.getvalue()
                assert "SPC 分析摘要" in output
                assert "指标总数" in output
                return

        pytest.skip("样本数据文件不存在")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])