"""
Test SPC Engine Module - SPC 引擎整合模块测试
端到端测试，验证 baseline/ewma/control_limits/rule_engine 整合
"""

import pytest
import pandas as pd
import numpy as np
import sys
from pathlib import Path
import json

# 添加 src/python 到路径以便导入
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))

from src.python.spc.spc_engine import (
    run_spc,
    run_spc_by_metric,
    SPCConfig,
    SPCResult,
    SPCMetricResult,
)
from src.python.spc.rules import AlertSeverity, AlertType


class TestSPCConfig:
    """测试 SPCConfig 配置类"""

    def test_default_config(self):
        """测试默认配置"""
        config = SPCConfig.default()
        assert config.lambda_ == 0.3
        assert config.k == 3.0
        assert config.window_size == 0
        assert config.ddof == 1
        assert config.special_events is None
        assert config.rule_config is None

    def test_custom_config(self):
        """测试自定义配置"""
        config = SPCConfig(
            lambda_=0.5,
            k=2.5,
            window_size=20,
            ddof=0
        )
        assert config.lambda_ == 0.5
        assert config.k == 2.5
        assert config.window_size == 20
        assert config.ddof == 0


class TestRunSPC:
    """测试 run_spc 端到端函数"""

    def _create_test_data(self, metric_name="test_metric", n_periods=24, mean=50.0, std=5.0, seed=42):
        """创建测试数据"""
        np.random.seed(seed)
        dates = pd.date_range("2023-01-01", periods=n_periods, freq="MS")
        values = np.random.normal(mean, std, n_periods).tolist()
        df = pd.DataFrame({
            "metric_name": metric_name,
            "date": dates,
            "value": values
        })
        return df

    def test_run_spc_single_metric(self):
        """测试单个指标 SPC 分析"""
        df = self._create_test_data(metric_name="剖宫产率", mean=41.0, std=4.0)

        result = run_spc(df)

        assert isinstance(result, SPCResult)
        assert "剖宫产率" in result.metrics
        assert result.summary["total_metrics"] == 1

        metric_result = result.metrics["剖宫产率"]
        assert isinstance(metric_result, SPCMetricResult)
        assert metric_result.metric_name == "剖宫产率"
        assert 39 < metric_result.baseline.mean < 43  # 均值应在范围内
        assert metric_result.n_data_points == 24
        assert len(metric_result.ewma_result.ewma_values) == 24

    def test_run_spc_multiple_metrics(self):
        """测试多指标 SPC 分析"""
        df1 = self._create_test_data(metric_name="剖宫产率", mean=41.0, std=4.0)
        df2 = self._create_test_data(metric_name="抗菌药物使用强度", mean=55.0, std=8.0)
        df = pd.concat([df1, df2], ignore_index=True)

        result = run_spc(df)

        assert result.summary["total_metrics"] == 2
        assert "剖宫产率" in result.metrics
        assert "抗菌药物使用强度" in result.metrics

    def test_run_spc_with_window(self):
        """测试滑动窗口 SPC 分析"""
        # 创建有趋势的数据：前12期均值50，后12期均值60
        dates = pd.date_range("2023-01-01", periods=24, freq="MS")
        values = list(np.random.normal(50, 5, 12)) + list(np.random.normal(60, 5, 12))
        df = pd.DataFrame({
            "metric_name": "test_metric",
            "date": dates,
            "value": values
        })

        # 全量数据基线
        result_full = run_spc(df, SPCConfig(window_size=0))
        # 滑动窗口基线（只用最近12期）
        result_window = run_spc(df, SPCConfig(window_size=12))

        # 滑动窗口的均值应接近后期数据（60附近）
        assert 55 < result_window.metrics["test_metric"].baseline.mean < 65
        # 全量数据的均值应在50-60之间
        assert 48 < result_full.metrics["test_metric"].baseline.mean < 62

    def test_run_spc_custom_lambda(self):
        """测试自定义 lambda 参数"""
        df = self._create_test_data(mean=50.0, std=5.0)

        result = run_spc(df, SPCConfig(lambda_=0.1))

        assert result.config.lambda_ == 0.1
        assert result.metrics["test_metric"].ewma_result.params.lambda_ == 0.1

    def test_run_spc_custom_k(self):
        """测试自定义 k 参数"""
        df = self._create_test_data(mean=50.0, std=5.0)

        result = run_spc(df, SPCConfig(k=2.5))

        assert result.config.k == 2.5
        assert result.metrics["test_metric"].control_limits.k == 2.5

    def test_run_spc_missing_columns(self):
        """测试缺少必要列时的错误处理"""
        df = pd.DataFrame({
            "metric_name": ["test"],
            "date": ["2023-01-01"]
            # 缺少 value 列
        })

        with pytest.raises(ValueError, match="数据缺少必要列"):
            run_spc(df)

    def test_run_spc_filter_metrics(self):
        """测试指定指标列表"""
        df1 = self._create_test_data(metric_name="指标A", mean=41.0)
        df2 = self._create_test_data(metric_name="指标B", mean=55.0)
        df = pd.concat([df1, df2], ignore_index=True)

        result = run_spc(df, metric_names=["指标A"])

        assert result.summary["total_metrics"] == 1
        assert "指标A" in result.metrics
        assert "指标B" not in result.metrics


class TestRunSPCByMetric:
    """测试 run_spc_by_metric 单指标便捷函数"""

    def _create_test_data(self):
        """创建测试数据"""
        np.random.seed(42)
        dates = pd.date_range("2023-01-01", periods=24, freq="MS")
        values = np.random.normal(50.0, 5.0, 24).tolist()
        df = pd.DataFrame({
            "metric_name": "test_metric",
            "date": dates,
            "value": values
        })
        return df

    def test_run_spc_by_metric(self):
        """测试单指标便捷函数"""
        df = self._create_test_data()

        result = run_spc_by_metric(df, "test_metric")

        assert isinstance(result, SPCMetricResult)
        assert result.metric_name == "test_metric"
        assert 48 < result.baseline.mean < 52

    def test_run_spc_by_metric_custom_params(self):
        """测试自定义参数"""
        df = self._create_test_data()

        result = run_spc_by_metric(
            df, "test_metric",
            lambda_=0.2,
            k=2.0,
            window_size=12
        )

        assert result.ewma_result.params.lambda_ == 0.2
        assert result.control_limits.k == 2.0
        assert result.analysis_window == 12


class TestSPCResultSerialization:
    """测试 SPCResult JSON 序列化"""

    def _create_test_data(self):
        """创建测试数据"""
        np.random.seed(42)
        dates = pd.date_range("2023-01-01", periods=12, freq="MS")
        values = np.random.normal(50.0, 5.0, 12).tolist()
        df = pd.DataFrame({
            "metric_name": "test_metric",
            "date": dates,
            "value": values
        })
        return df

    def test_to_dict(self):
        """测试 to_dict 方法"""
        df = self._create_test_data()
        result = run_spc(df)

        result_dict = result.to_dict()

        assert "metrics" in result_dict
        assert "config" in result_dict
        assert "summary" in result_dict
        assert "test_metric" in result_dict["metrics"]

    def test_json_serialization(self):
        """测试 JSON 序列化（无 NaN/Undefined）"""
        df = self._create_test_data()
        result = run_spc(df)

        result_dict = result.to_dict()
        json_str = json.dumps(result_dict, ensure_ascii=False)

        # 应该能够成功序列化，不抛出异常
        assert isinstance(json_str, str)
        assert "test_metric" in json_str

        # 反序列化验证
        parsed = json.loads(json_str)
        assert parsed["summary"]["total_metrics"] == 1


class TestSPCResultSummary:
    """测试 SPC 结果汇总信息"""

    def _create_data_with_anomalies(self):
        """创建包含异常的数据"""
        np.random.seed(42)
        dates = pd.date_range("2023-01-01", periods=24, freq="MS")
        # 前20期正常，第21期异常高，第22-24期恢复正常
        values = list(np.random.normal(50.0, 5.0, 20)) + [80.0] + list(np.random.normal(50.0, 5.0, 3))
        df = pd.DataFrame({
            "metric_name": "异常测试",
            "date": dates,
            "value": values
        })
        return df

    def test_summary_counts(self):
        """测试汇总计数"""
        df = self._create_data_with_anomalies()
        result = run_spc(df)

        assert result.summary["total_metrics"] == 1
        assert result.summary["total_alerts"] >= 0
        assert result.summary["critical_alerts"] >= 0
        assert result.summary["warn_alerts"] >= 0
        assert result.summary["info_alerts"] >= 0

    def test_alert_classification(self):
        """测试告警分类统计"""
        df = self._create_data_with_anomalies()
        result = run_spc(df)

        total = result.summary["total_alerts"]
        critical = result.summary["critical_alerts"]
        warn = result.summary["warn_alerts"]
        info = result.summary["info_alerts"]

        # 验证计数逻辑正确
        assert total == critical + warn + info
        assert all(x >= 0 for x in [critical, warn, info])


class TestControlLimitsCalculation:
    """测试控制限计算正确性"""

    def test_control_limits_match_formula(self):
        """测试控制限公式正确性"""
        # 使用固定值，确保 σ=5
        # 固定序列：所有值都是50，标准差会是0，所以改用已知方差的序列
        dates = pd.date_range("2023-01-01", periods=24, freq="MS")
        # 使用固定序列使得 σ ≈ 5
        np.random.seed(42)
        values = 50 + 5 * np.random.randn(24)
        df = pd.DataFrame({
            "metric_name": "test",
            "date": dates,
            "value": values
        })

        result = run_spc(df, SPCConfig(lambda_=0.3, k=3.0))

        metric = result.metrics["test"]
        mean_val = metric.baseline.mean
        std_val = metric.baseline.std
        lambda_ = 0.3
        k = 3.0
        variance_multiplier = np.sqrt(lambda_ / (2 - lambda_))

        # 验证控制限公式: UCL = μ + k * σ * sqrt(λ/(2-λ))
        expected_ucl = mean_val + k * std_val * variance_multiplier
        expected_lcl = mean_val - k * std_val * variance_multiplier

        # 验证控制限参数正确
        assert abs(metric.control_limits.ucl - expected_ucl) < 0.001
        assert abs(metric.control_limits.lcl - expected_lcl) < 0.001
        assert abs(metric.control_limits.variance_multiplier - variance_multiplier) < 0.001


class TestEdgeCases:
    """测试边界情况"""

    def test_single_data_point(self):
        """测试单数据点"""
        dates = pd.date_range("2023-01-01", periods=1, freq="MS")
        df = pd.DataFrame({
            "metric_name": "test",
            "date": dates,
            "value": [50.0]
        })

        # 单数据点可能导致某些计算失败，但应该优雅处理
        try:
            result = run_spc(df)
            # 如果成功，结果应该合理
            assert "test" in result.metrics
        except ValueError:
            # 单数据点不足以进行 SPC 分析，这是预期行为
            pass

    def test_constant_values(self):
        """测试常数值（标准差为0）"""
        dates = pd.date_range("2023-01-01", periods=10, freq="MS")
        df = pd.DataFrame({
            "metric_name": "test",
            "date": dates,
            "value": [50.0] * 10
        })

        # 常数值应该被处理（避免除零）
        result = run_spc(df)
        assert result.metrics["test"].baseline.std > 0  # 标准差应被调整

    def test_empty_dataframe(self):
        """测试空 DataFrame"""
        df = pd.DataFrame(columns=["metric_name", "date", "value"])

        with pytest.raises(ValueError):
            run_spc(df)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
