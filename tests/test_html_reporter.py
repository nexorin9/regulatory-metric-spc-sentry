"""
HTML Reporter Tests - HTML 控制图生成器测试
"""

import pytest
import sys
import numpy as np
import pandas as pd
from pathlib import Path

# 添加 src/python 到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))

from src.python.reporting.html_reporter import (
    generate_report,
    write_report,
    HTMLReporter,
    _get_alert_point_indices,
    _escape_js_string,
    _sanitize_value,
)


class TestSanitizeValue:
    """测试 _sanitize_value 函数"""

    def test_sanitize_nan(self):
        import math
        assert _sanitize_value(float('nan')) is None

    def test_sanitize_inf(self):
        assert _sanitize_value(float('inf')) is None
        assert _sanitize_value(float('-inf')) is None

    def test_sanitize_normal_float(self):
        assert _sanitize_value(3.14) == 3.14

    def test_sanitize_dict(self):
        result = _sanitize_value({"a": float('nan'), "b": 2.0})
        assert result["a"] is None
        assert result["b"] == 2.0

    def test_sanitize_list(self):
        result = _sanitize_value([float('nan'), 1.0, float('inf')])
        assert result[0] is None
        assert result[1] == 1.0
        assert result[2] is None


class TestEscapeJsString:
    """测试 _escape_js_string 函数"""

    def test_escape_normal_string(self):
        assert _escape_js_string("hello") == "hello"

    def test_escape_single_quote(self):
        assert _escape_js_string("it's") == "it\\'s"

    def test_escape_backslash(self):
        assert _escape_js_string("path\\file") == "path\\\\file"

    def test_escape_newline(self):
        assert _escape_js_string("line1\nline2") == "line1\\nline2"

    def test_escape_none(self):
        assert _escape_js_string(None) == ""

    def test_escape_chinese(self):
        assert _escape_js_string("剖宫产率") == "剖宫产率"


class TestGetAlertPointIndices:
    """测试 _get_alert_point_indices 函数"""

    def test_exact_match(self):
        alerts = [
            {"date": "2023-01-01", "severity": "CRITICAL", "alert_type": "POINT_OUTSIDE"}
        ]
        dates = ["2023-01-01", "2023-02-01", "2023-03-01"]
        result = _get_alert_point_indices(alerts, dates)
        assert 0 in result
        assert result[0]["severity"] == "CRITICAL"

    def test_no_match(self):
        alerts = [{"date": "2023-12-01", "severity": "WARN"}]
        dates = ["2023-01-01", "2023-02-01", "2023-03-01"]
        result = _get_alert_point_indices(alerts, dates)
        assert len(result) == 0

    def test_empty_alerts(self):
        alerts = []
        dates = ["2023-01-01", "2023-02-01"]
        result = _get_alert_point_indices(alerts, dates)
        assert len(result) == 0


class TestHTMLReporter:
    """测试 HTMLReporter 类"""

    @pytest.fixture
    def spc_result(self):
        """创建 SPC 测试结果"""
        from src.python.spc.spc_engine import run_spc

        np.random.seed(42)
        dates = pd.date_range("2023-01-01", periods=24, freq="MS")

        # 剖宫产率 - 有异常点
        values1 = np.random.normal(50.0, 5.0, 24).tolist()
        values1[10] = 68.0  # 异常点

        # 抗菌药物使用强度 - 有异常点
        values2 = np.random.normal(40.0, 3.0, 24).tolist()
        values2[15] = 55.0  # 异常点

        df1 = pd.DataFrame({
            "metric_name": "剖宫产率",
            "date": dates,
            "value": values1
        })

        df2 = pd.DataFrame({
            "metric_name": "抗菌药物使用强度",
            "date": dates,
            "value": values2
        })

        df = pd.concat([df1, df2], ignore_index=True)

        result = run_spc(df)
        return result

    def test_generate_report(self, spc_result):
        """测试生成 HTML 报告"""
        reporter = HTMLReporter()
        html = reporter.generate(spc_result)

        assert isinstance(html, str)
        assert len(html) > 0
        assert "chart.js" in html.lower()
        assert "剖宫产率" in html
        assert "抗菌药物使用强度" in html

    def test_generate_report_contains_chart_elements(self, spc_result):
        """测试报告包含必要的图表元素"""
        reporter = HTMLReporter()
        html = reporter.generate(spc_result)

        # 检查包含 Chart.js CDN
        assert "chart.js" in html.lower()

        # 检查包含 Canvas 元素
        assert "<canvas" in html

        # 检查包含告警表格
        assert "告警详情" in html

        # 检查包含汇总卡片
        assert "严重告警" in html
        assert "警告告警" in html

    def test_generate_report_contains_metrics_data(self, spc_result):
        """测试报告包含指标数据"""
        reporter = HTMLReporter()
        html = reporter.generate(spc_result)

        # 检查包含 EWMA 数据
        assert "EWMA" in html

        # 检查包含 UCL/LCL
        assert "UCL" in html
        assert "LCL" in html

    def test_write_report(self, spc_result, tmp_path):
        """测试写入 HTML 报告文件"""
        reporter = HTMLReporter()
        output_path = tmp_path / "test_report.html"

        reporter.write(spc_result, output_path)

        assert output_path.exists()
        content = output_path.read_text(encoding="utf-8")
        assert len(content) > 0
        assert "chart.js" in content.lower()

    def test_generate_report_with_custom_template(self, spc_result, tmp_path):
        """测试使用自定义模板生成报告"""
        # 创建自定义模板
        template_content = '''
<!DOCTYPE html>
<html>
<head><title>{{title}}</title></head>
<body>
<h1>{{title}}</h1>
<div class="charts">{{chart_content}}</div>
</body>
</html>
'''
        template_path = tmp_path / "custom_template.html"
        template_path.write_text(template_content, encoding="utf-8")

        # 使用自定义模板生成
        reporter = HTMLReporter(template_path=template_path)
        html = reporter.generate(spc_result)

        assert "<!DOCTYPE html>" in html
        assert "<h1>" in html

    def test_alert_severity_colors(self, spc_result):
        """测试告警严重程度颜色"""
        reporter = HTMLReporter()
        html = reporter.generate(spc_result)

        # 检查包含 CRITICAL/WARN/INFO 样式
        assert "badge critical" in html or "critical" in html
        assert "badge warn" in html or "warn" in html
        assert "badge info" in html or "info" in html

    def test_tabs_for_multiple_metrics(self, spc_result):
        """测试多指标选项卡"""
        reporter = HTMLReporter()
        html = reporter.generate(spc_result)

        # 检查包含选项卡按钮
        assert 'class="tab' in html
        assert 'onclick="showChart' in html


class TestHTMLReporterIntegration:
    """集成测试：真实数据流程"""

    def test_full_pipeline(self, tmp_path):
        """测试完整的数据处理到 HTML 生成流程"""
        from src.python.reporting.json_reporter import JSONReporter

        # 1. 创建样本数据
        np.random.seed(123)
        dates = pd.date_range("2024-01-01", periods=36, freq="MS")

        metrics_data = []
        for metric_name, base_value, std_dev in [
            ("平均住院日", 7.5, 0.5),
            ("院感发生率", 0.02, 0.005),
        ]:
            values = np.random.normal(base_value, std_dev, 36).tolist()
            # 添加几个异常点
            values[12] = base_value + 3 * std_dev
            values[24] = base_value - 3 * std_dev

            for date, value in zip(dates, values):
                metrics_data.append({
                    "metric_name": metric_name,
                    "date": date,
                    "value": value
                })

        df = pd.DataFrame(metrics_data)

        # 2. 运行 SPC 分析
        from src.python.spc.spc_engine import run_spc
        result = run_spc(df)

        # 3. 生成 JSON 报告（验证 JSON 输出）
        json_reporter = JSONReporter()
        json_output = tmp_path / "report.json"
        json_reporter.write(result, json_output)
        assert json_output.exists()

        # 4. 生成 HTML 报告
        html_reporter = HTMLReporter()
        html_output = tmp_path / "report.html"
        html_reporter.write(result, html_output)
        assert html_output.exists()

        # 5. 验证 HTML 内容
        html_content = html_output.read_text(encoding="utf-8")
        assert len(html_content) > 1000  # 足够长的 HTML
        assert "平均住院日" in html_content
        assert "院感发生率" in html_content
        assert "chart.js" in html_content.lower()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])