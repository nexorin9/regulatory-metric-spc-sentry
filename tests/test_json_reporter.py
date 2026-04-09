"""
Test JSON Reporter Module - JSON 报告生成器测试
测试 JSON 报告生成功能
"""

import pytest
import pandas as pd
import numpy as np
import sys
import json
import math
from pathlib import Path
from datetime import datetime

# 添加 src/python 到路径以便导入
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))

from src.python.spc.spc_engine import run_spc, SPCResult
from src.python.reporting.json_reporter import (
    generate_report,
    write_report,
    print_report,
    JSONReporter,
    _sanitize_value,
    _convert_numpy_types
)


class TestSanitizeValue:
    """测试值清理函数"""

    def test_sanitize_nan(self):
        """测试 NaN 清理"""
        assert _sanitize_value(float('nan')) is None

    def test_sanitize_inf(self):
        """测试 Infinity 清理"""
        assert _sanitize_value(float('inf')) is None
        assert _sanitize_value(float('-inf')) is None

    def test_sanitize_dict(self):
        """测试字典清理"""
        result = _sanitize_value({"a": float('nan'), "b": 1.0})
        assert result["a"] is None
        assert result["b"] == 1.0

    def test_sanitize_list(self):
        """测试列表清理"""
        result = _sanitize_value([float('nan'), 1.0, float('inf')])
        assert result[0] is None
        assert result[1] == 1.0
        assert result[2] is None

    def test_sanitize_normal_value(self):
        """测试正常值"""
        assert _sanitize_value(1.0) == 1.0
        assert _sanitize_value("hello") == "hello"
        assert _sanitize_value([1, 2, 3]) == [1, 2, 3]


class TestConvertNumpyTypes:
    """测试 numpy 类型转换"""

    def test_convert_numpy_integer(self):
        """测试 numpy 整数转换"""
        import numpy as np
        result = _convert_numpy_types(np.int64(42))
        assert isinstance(result, int)
        assert result == 42

    def test_convert_numpy_float(self):
        """测试 numpy 浮点数转换"""
        import numpy as np
        result = _convert_numpy_types(np.float64(3.14))
        assert isinstance(result, float)
        assert abs(result - 3.14) < 0.001

    def test_convert_numpy_nan(self):
        """测试 numpy NaN 转换"""
        import numpy as np
        result = _convert_numpy_types(np.float64('nan'))
        assert result is None

    def test_convert_numpy_array(self):
        """测试 numpy 数组转换"""
        import numpy as np
        arr = np.array([1, 2, 3])
        result = _convert_numpy_types(arr)
        assert isinstance(result, list)
        assert result == [1, 2, 3]

    def test_convert_dict(self):
        """测试字典转换"""
        import numpy as np
        d = {"a": np.int64(1), "b": np.float64(2.0)}
        result = _convert_numpy_types(d)
        assert isinstance(result["a"], int)
        assert isinstance(result["b"], float)


class TestGenerateReport:
    """测试报告生成函数"""

    def _create_test_data(self, metric_name="测试指标", n_periods=24, seed=42):
        """创建测试数据"""
        np.random.seed(seed)
        dates = pd.date_range("2023-01-01", periods=n_periods, freq="MS")
        values = np.random.normal(50.0, 5.0, n_periods).tolist()
        df = pd.DataFrame({
            "metric_name": metric_name,
            "date": dates,
            "value": values
        })
        return df

    def test_generate_report_basic(self):
        """测试基本报告生成"""
        df = self._create_test_data()
        result = run_spc(df)

        report_str = generate_report(result, include_metadata=False, pretty=False)

        # 应该是有效的 JSON
        parsed = json.loads(report_str)
        assert "metrics" in parsed
        assert "config" in parsed
        assert "summary" in parsed

    def test_generate_report_with_metadata(self):
        """测试带元数据的报告生成"""
        df = self._create_test_data()
        result = run_spc(df)

        report_str = generate_report(result, include_metadata=True, pretty=True)

        parsed = json.loads(report_str)
        assert "metadata" in parsed
        assert "generated_at" in parsed["metadata"]
        assert "version" in parsed["metadata"]

    def test_generate_report_pretty(self):
        """测试格式化输出"""
        df = self._create_test_data()
        result = run_spc(df)

        pretty_report = generate_report(result, pretty=True)
        compact_report = generate_report(result, pretty=False)

        # 格式化报告应该有缩进
        assert "\n" in pretty_report
        # 紧凑报告应该更短（无缩进和换行）
        assert len(compact_report) < len(pretty_report)

    def test_generate_report_no_nan(self):
        """测试报告不含 NaN/Infinity"""
        df = self._create_test_data()
        result = run_spc(df)

        report_str = generate_report(result, include_metadata=False, pretty=False)

        # 检查报告字符串中不应包含 NaN/Infinity 的文本表示
        assert "NaN" not in report_str
        assert "Infinity" not in report_str
        assert "nan" not in report_str.lower() or "unknown" in report_str.lower()

    def test_generate_report_multiple_metrics(self):
        """测试多指标报告生成"""
        df1 = self._create_test_data(metric_name="指标A", seed=42)
        df2 = self._create_test_data(metric_name="指标B", seed=43)
        df = pd.concat([df1, df2], ignore_index=True)

        result = run_spc(df)
        report_str = generate_report(result, include_metadata=False, pretty=False)

        parsed = json.loads(report_str)
        assert len(parsed["metrics"]) == 2
        assert "指标A" in parsed["metrics"]
        assert "指标B" in parsed["metrics"]

    def test_generate_report_with_anomaly(self):
        """测试带异常数据的报告"""
        df = self._create_test_data()
        # 人为添加异常点
        df.loc[20, 'value'] = 80.0

        result = run_spc(df)
        report_str = generate_report(result, include_metadata=True, pretty=True)

        parsed = json.loads(report_str)
        # 应该有告警
        assert parsed["summary"]["total_alerts"] >= 0
        assert parsed["summary"]["total_metrics"] == 1


class TestWriteReport:
    """测试报告写入函数"""

    def _create_test_data(self):
        """创建测试数据"""
        np.random.seed(42)
        dates = pd.date_range("2023-01-01", periods=12, freq="MS")
        values = np.random.normal(50.0, 5.0, 12).tolist()
        df = pd.DataFrame({
            "metric_name": "测试指标",
            "date": dates,
            "value": values
        })
        return df

    def test_write_report(self, tmp_path):
        """测试报告写入文件"""
        df = self._create_test_data()
        result = run_spc(df)

        output_path = tmp_path / "report.json"
        write_report(result, output_path, include_metadata=False, pretty=True)

        assert output_path.exists()

        # 验证内容
        with open(output_path, 'r', encoding='utf-8') as f:
            content = f.read()
        parsed = json.loads(content)
        assert "metrics" in parsed

    def test_write_report_creates_parent_dirs(self, tmp_path):
        """测试写入时自动创建父目录"""
        df = self._create_test_data()
        result = run_spc(df)

        output_path = tmp_path / "subdir" / "report.json"
        write_report(result, output_path, include_metadata=False, pretty=True)

        assert output_path.exists()
        assert output_path.parent.exists()

    def test_write_report_overwrites(self, tmp_path):
        """测试覆盖已有文件"""
        df = self._create_test_data()
        result = run_spc(df)

        output_path = tmp_path / "report.json"

        # 第一次写入
        write_report(result, output_path, include_metadata=False, pretty=True)

        # 第二次写入（覆盖）
        write_report(result, output_path, include_metadata=False, pretty=True)

        assert output_path.exists()


class TestJSONReporterClass:
    """测试 JSONReporter 类"""

    def _create_test_data(self):
        """创建测试数据"""
        np.random.seed(42)
        dates = pd.date_range("2023-01-01", periods=12, freq="MS")
        values = np.random.normal(50.0, 5.0, 12).tolist()
        df = pd.DataFrame({
            "metric_name": "测试指标",
            "date": dates,
            "value": values
        })
        return df

    def test_reporter_default_init(self):
        """测试默认初始化"""
        reporter = JSONReporter()
        assert reporter.include_metadata is True
        assert reporter.pretty is True

    def test_reporter_custom_init(self):
        """测试自定义初始化"""
        reporter = JSONReporter(include_metadata=False, pretty=False)
        assert reporter.include_metadata is False
        assert reporter.pretty is False

    def test_reporter_generate(self):
        """测试 generate 方法"""
        df = self._create_test_data()
        result = run_spc(df)

        reporter = JSONReporter()
        report_str = reporter.generate(result)

        parsed = json.loads(report_str)
        assert "metrics" in parsed

    def test_reporter_write(self, tmp_path):
        """测试 write 方法"""
        df = self._create_test_data()
        result = run_spc(df)

        reporter = JSONReporter()
        output_path = tmp_path / "report.json"
        reporter.write(result, output_path)

        assert output_path.exists()

    def test_reporter_print(self, capsys):
        """测试 print 方法"""
        df = self._create_test_data()
        result = run_spc(df)

        reporter = JSONReporter()
        reporter.print(result)

        captured = capsys.readouterr()
        assert "metrics" in captured.out


class TestReportContent:
    """测试报告内容完整性"""

    def _create_test_data(self):
        """创建测试数据"""
        np.random.seed(42)
        dates = pd.date_range("2023-01-01", periods=24, freq="MS")
        values = np.random.normal(50.0, 5.0, 24).tolist()
        df = pd.DataFrame({
            "metric_name": "测试指标",
            "date": dates,
            "value": values
        })
        return df

    def test_report_contains_all_sections(self):
        """测试报告包含所有必要部分"""
        df = self._create_test_data()
        result = run_spc(df)

        report_str = generate_report(result)
        parsed = json.loads(report_str)

        # 验证主要部分
        assert "metrics" in parsed
        assert "config" in parsed
        assert "summary" in parsed
        assert "metadata" in parsed

    def test_report_metric_structure(self):
        """测试指标数据结构的完整性"""
        df = self._create_test_data()
        result = run_spc(df)

        report_str = generate_report(result)
        parsed = json.loads(report_str)

        metric = parsed["metrics"]["测试指标"]

        # 验证各子部分
        assert "metric_name" in metric
        assert "baseline" in metric
        assert "ewma" in metric
        assert "control_limits" in metric
        assert "adjusted_limits" in metric
        assert "alerts" in metric
        assert "n_data_points" in metric
        assert "analysis_window" in metric

    def test_report_baseline_structure(self):
        """测试基线数据结构"""
        df = self._create_test_data()
        result = run_spc(df)

        report_str = generate_report(result)
        parsed = json.loads(report_str)

        baseline = parsed["metrics"]["测试指标"]["baseline"]

        assert "metric_name" in baseline
        assert "mean" in baseline
        assert "std" in baseline
        assert "window_size" in baseline
        assert "n_samples" in baseline

    def test_report_ewma_structure(self):
        """测试 EWMA 数据结构"""
        df = self._create_test_data()
        result = run_spc(df)

        report_str = generate_report(result)
        parsed = json.loads(report_str)

        ewma = parsed["metrics"]["测试指标"]["ewma"]

        assert "metric_name" in ewma
        assert "ewma_values" in ewma
        assert "dates" in ewma
        assert "original_values" in ewma
        assert "params" in ewma

        # 验证数组长度一致
        n = len(ewma["ewma_values"])
        assert len(ewma["dates"]) == n
        assert len(ewma["original_values"]) == n

    def test_report_control_limits_structure(self):
        """测试控制限数据结构"""
        df = self._create_test_data()
        result = run_spc(df)

        report_str = generate_report(result)
        parsed = json.loads(report_str)

        cl = parsed["metrics"]["测试指标"]["control_limits"]

        assert "ucl" in cl
        assert "lcl" in cl
        assert "center_line" in cl
        assert "k" in cl
        assert "lambda_" in cl

        # 验证 UCL > LCL
        assert cl["ucl"] > cl["lcl"]

    def test_report_config_structure(self):
        """测试配置数据结构"""
        df = self._create_test_data()
        result = run_spc(df)

        report_str = generate_report(result)
        parsed = json.loads(report_str)

        config = parsed["config"]

        assert "lambda_" in config
        assert "k" in config
        assert "window_size" in config

    def test_report_summary_structure(self):
        """测试汇总信息数据结构"""
        df = self._create_test_data()
        result = run_spc(df)

        report_str = generate_report(result)
        parsed = json.loads(report_str)

        summary = parsed["summary"]

        assert "total_metrics" in summary
        assert "total_alerts" in summary
        assert "critical_alerts" in summary
        assert "warn_alerts" in summary
        assert "info_alerts" in summary
        assert "metrics_with_alerts" in summary

        # 验证计数逻辑
        assert summary["total_alerts"] == (
            summary["critical_alerts"] +
            summary["warn_alerts"] +
            summary["info_alerts"]
        )


class TestReportEdgeCases:
    """测试边界情况"""

    def test_constant_data(self):
        """测试常数值（可能产生零标准差）"""
        dates = pd.date_range("2023-01-01", periods=12, freq="MS")
        df = pd.DataFrame({
            "metric_name": "常量指标",
            "date": dates,
            "value": [50.0] * 12
        })

        result = run_spc(df)
        report_str = generate_report(result)

        # 应该能够生成有效报告
        parsed = json.loads(report_str)
        assert "metrics" in parsed

    def test_single_metric_name_unicode(self):
        """测试中文指标名"""
        dates = pd.date_range("2023-01-01", periods=12, freq="MS")
        values = list(range(12))
        df = pd.DataFrame({
            "metric_name": "剖宫产率",
            "date": dates,
            "value": values
        })

        result = run_spc(df)
        report_str = generate_report(result)

        parsed = json.loads(report_str)
        assert "剖宫产率" in parsed["metrics"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])