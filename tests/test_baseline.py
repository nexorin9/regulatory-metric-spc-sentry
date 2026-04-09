"""
Test Baseline Module - 基线计算模块测试
"""

import pytest
import pandas as pd
import numpy as np
import sys
from pathlib import Path

# 添加 src/python 到路径以便导入
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))

from src.python.spc.baseline import (
    compute_baseline,
    compute_baseline_by_metric,
    BaselineParams
)


class TestComputeBaseline:
    """测试 compute_baseline 函数"""

    def test_basic_normal_distribution(self):
        """测试正态分布数据的基线计算"""
        np.random.seed(42)
        values = np.random.normal(loc=50.0, scale=5.0, size=30)
        dates = pd.date_range("2023-01-01", periods=30, freq="MS")
        df = pd.DataFrame({
            "metric_name": "test_metric",
            "date": dates,
            "value": values
        })

        params = compute_baseline(df)

        assert isinstance(params, BaselineParams)
        assert params.metric_name == "test_metric"
        assert 48 < params.mean < 52  # 均值应在 48-52 范围内
        assert 3 < params.std < 7    # 标准差应在 3-7 范围内
        assert params.n_samples == 30
        assert params.window_size == 30

    def test_sliding_window(self):
        """测试滑动窗口基线计算"""
        # 创建有趋势的数据：前20期均值50，后10期均值60
        values = list(np.random.normal(50, 5, 20)) + list(np.random.normal(60, 5, 10))
        dates = pd.date_range("2023-01-01", periods=30, freq="MS")
        df = pd.DataFrame({
            "metric_name": "test_metric",
            "date": dates,
            "value": values
        })

        # 使用全部数据
        params_all = compute_baseline(df, window_size=0)
        # 使用最近 10 期
        params_window = compute_baseline(df, window_size=10)

        # 窗口基线的均值应接近 60（最近 10 期），而非 50（全部）
        assert params_window.n_samples == 10
        assert abs(params_window.mean - 60) < 5  # 应接近 60
        assert abs(params_all.mean - 55) < 5     # 全部数据均值约 55

    def test_sample_std_ddof(self):
        """测试标准差自由度参数"""
        values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        dates = pd.date_range("2023-01-01", periods=10, freq="MS")
        df = pd.DataFrame({
            "metric_name": "test",
            "date": dates,
            "value": values
        })

        params_ddof0 = compute_baseline(df, ddof=0)
        params_ddof1 = compute_baseline(df, ddof=1)

        # 总体标准差（ddof=0）< 样本标准差（ddof=1）
        assert params_ddof0.std < params_ddof1.std

    def test_specify_metric_name(self):
        """测试指定指标名"""
        dates = pd.date_range("2023-01-01", periods=10, freq="MS")
        # 构造多指标数据，每指标10期
        df_a = pd.DataFrame({
            "metric_name": ["metric_a"] * 10,
            "date": dates,
            "value": list(range(10))
        })
        df_b = pd.DataFrame({
            "metric_name": ["metric_b"] * 10,
            "date": dates,
            "value": list(range(10, 20))
        })
        df = pd.concat([df_a, df_b], ignore_index=True)

        params = compute_baseline(df, metric_name="metric_a")
        assert params.metric_name == "metric_a"
        assert params.n_samples == 10

    def test_data_insufficient(self):
        """测试数据不足情况"""
        dates = pd.date_range("2023-01-01", periods=1, freq="MS")
        df = pd.DataFrame({
            "metric_name": "test",
            "date": dates,
            "value": [42.0]
        })

        with pytest.raises(ValueError, match="数据不足"):
            compute_baseline(df)

    def test_metric_not_exist(self):
        """测试不存在的指标"""
        dates = pd.date_range("2023-01-01", periods=10, freq="MS")
        df = pd.DataFrame({
            "metric_name": "actual_metric",
            "date": dates,
            "value": list(range(10))
        })

        with pytest.raises(ValueError, match="不存在"):
            compute_baseline(df, metric_name="non_existent")

    def test_zero_std_warning(self):
        """测试标准差接近零的警告"""
        dates = pd.date_range("2023-01-01", periods=10, freq="MS")
        df = pd.DataFrame({
            "metric_name": "constant_metric",
            "date": dates,
            "value": [50.0] * 10  # 所有值相同
        })

        import warnings
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            params = compute_baseline(df)
            # 应该触发警告
            assert len(w) >= 1
            assert "标准差接近 0" in str(w[-1].message)
            # 标准差应被设为一个很小的值
            assert params.std < 1e-6


class TestComputeBaselineByMetric:
    """测试 compute_baseline_by_metric 函数"""

    def test_multiple_metrics(self):
        """测试多指标批量计算"""
        dates = pd.date_range("2023-01-01", periods=20, freq="MS")
        df = pd.DataFrame({
            "metric_name": ["metric_a"] * 20 + ["metric_b"] * 20,
            "date": list(dates) * 2,
            "value": list(range(20)) * 2
        })

        results = compute_baseline_by_metric(df)

        assert len(results) == 2
        assert "metric_a" in results
        assert "metric_b" in results
        assert isinstance(results["metric_a"], BaselineParams)
        assert isinstance(results["metric_b"], BaselineParams)

    def test_partial_failure(self):
        """测试部分指标失败"""
        dates = pd.date_range("2023-01-01", periods=20, freq="MS")
        df = pd.DataFrame({
            "metric_name": ["good_metric"] * 20 + ["bad_metric"] * 1,
            "date": list(dates[:20]) + list(pd.date_range("2023-01-01", periods=1)),
            "value": list(range(20)) + [42.0]
        })

        # bad_metric 只有 1 期数据，应失败
        with pytest.raises(ValueError, match="bad_metric"):
            compute_baseline_by_metric(df)


class TestBaselineParams:
    """测试 BaselineParams 数据类"""

    def test_dataclass_fields(self):
        """测试数据类字段"""
        params = BaselineParams(
            metric_name="test",
            mean=50.0,
            std=5.0,
            window_size=20,
            n_samples=20,
            min_value=40.0,
            max_value=60.0,
            median=50.0
        )

        assert params.metric_name == "test"
        assert params.mean == 50.0
        assert params.std == 5.0
        assert params.window_size == 20
        assert params.n_samples == 20
        assert params.min_value == 40.0
        assert params.max_value == 60.0
        assert params.median == 50.0

    def test_immutability(self):
        """测试数据类不可变"""
        params = BaselineParams(
            metric_name="test",
            mean=50.0,
            std=5.0,
            window_size=20,
            n_samples=20,
            min_value=40.0,
            max_value=60.0,
            median=50.0
        )

        with pytest.raises(AttributeError):
            params.mean = 60.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
