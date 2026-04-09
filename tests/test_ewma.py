"""
Test EWMA Module - EWMA 计算模块测试
"""

import pytest
import pandas as pd
import numpy as np
import sys
from pathlib import Path

# 添加 src/python 到路径以便导入
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))

from src.python.spc.ewma import (
    compute_ewma,
    compute_ewma_by_metric,
    compute_ewma_recursive,
    verify_ewma_math,
    EWMAParams,
    EWMAResult
)


class TestComputeEWMAMath:
    """测试 EWMA 已知序列的数学验证"""

    def test_known_sequence(self):
        """测试已知序列的 EWMA 计算

        序列: [10, 12, 11, 13, 15], λ = 0.3
        EWMA_0 = 10
        EWMA_1 = 0.3 * 12 + 0.7 * 10 = 3.6 + 7.0 = 10.6
        EWMA_2 = 0.3 * 11 + 0.7 * 10.6 = 3.3 + 7.42 = 10.72
        EWMA_3 = 0.3 * 13 + 0.7 * 10.72 = 3.9 + 7.504 = 11.404
        EWMA_4 = 0.3 * 15 + 0.7 * 11.404 = 4.5 + 7.9828 = 12.4828
        """
        values = np.array([10.0, 12.0, 11.0, 13.0, 15.0])
        lambda_ = 0.3

        ewma, 收敛 = compute_ewma(values, lambda_=lambda_)

        # 验证 EWMA 值
        assert abs(ewma[0] - 10.0) < 1e-9
        assert abs(ewma[1] - 10.6) < 1e-6
        assert abs(ewma[2] - 10.72) < 1e-4
        assert abs(ewma[3] - 11.404) < 1e-3
        assert abs(ewma[4] - 12.4828) < 1e-3
        assert 收敛 is True

    def test_constant_sequence(self):
        """测试常数序列（无波动）"""
        values = np.array([50.0] * 10)
        ewma, 收敛 = compute_ewma(values, lambda_=0.3)

        # 常数序列的 EWMA 始终等于该常数
        np.testing.assert_allclose(ewma, 50.0, rtol=1e-9)

    def test_single_value(self):
        """测试单值序列"""
        values = np.array([42.0])
        ewma, 收敛 = compute_ewma(values, lambda_=0.3)

        assert len(ewma) == 1
        assert ewma[0] == 42.0

    def test_lambda_bounds(self):
        """测试 λ 边界值"""
        values = np.array([10.0, 20.0, 30.0])

        # λ = 1 时，EWMA_t = x_t
        ewma_1, _ = compute_ewma(values, lambda_=1.0)
        np.testing.assert_allclose(ewma_1, values, rtol=1e-9)

        # λ 接近 0 时，EWMA 几乎不变
        ewma_small, _ = compute_ewma(values, lambda_=0.01)
        assert abs(ewma_small[-1] - ewma_small[0]) < abs(values[-1] - values[0])

    def test_invalid_lambda(self):
        """测试无效 λ 值"""
        values = np.array([10.0, 20.0])

        with pytest.raises(ValueError, match="lambda_ 必须在"):
            compute_ewma(values, lambda_=0)

        with pytest.raises(ValueError, match="lambda_ 必须在"):
            compute_ewma(values, lambda_=-0.5)

        with pytest.raises(ValueError, match="lambda_ 必须在"):
            compute_ewma(values, lambda_=1.5)

    def test_empty_values(self):
        """测试空序列"""
        values = np.array([])

        with pytest.raises(ValueError, match="数据序列为空"):
            compute_ewma(values)

    def test_return_last_only(self):
        """测试仅返回最后一个 EWMA 值"""
        values = np.array([10.0, 12.0, 11.0, 13.0, 15.0])
        ewma_last, 收敛 = compute_ewma(values, lambda_=0.3, return_all=False)

        assert len(ewma_last) == 1

    def test_custom_initial_value(self):
        """测试自定义初始值"""
        values = np.array([10.0, 12.0, 11.0])
        initial = 100.0

        ewma_custom, _ = compute_ewma(values, lambda_=0.3, initial_value=initial)
        ewma_default, _ = compute_ewma(values, lambda_=0.3, initial_value=None)

        # 第一个值不同
        assert ewma_custom[0] == 100.0
        assert ewma_default[0] == 10.0

        # 后续值因初始值不同而略有差异


class TestComputeEWMAByMetric:
    """测试按指标计算 EWMA"""

    def test_basic_metric(self):
        """测试基本指标 EWMA 计算"""
        dates = pd.date_range("2023-01-01", periods=10, freq="MS")
        df = pd.DataFrame({
            "metric_name": ["test_metric"] * 10,
            "date": dates,
            "value": [10.0, 12.0, 11.0, 13.0, 15.0, 14.0, 16.0, 18.0, 17.0, 19.0]
        })

        result = compute_ewma_by_metric(df, "test_metric", lambda_=0.3)

        assert isinstance(result, EWMAResult)
        assert result.metric_name == "test_metric"
        assert len(result.ewma_values) == 10
        assert len(result.dates) == 10
        assert len(result.original_values) == 10
        assert result.params.lambda_ == 0.3
        assert result.params.n_samples == 10

    def test_metric_not_exist(self):
        """测试不存在的指标"""
        dates = pd.date_range("2023-01-01", periods=10, freq="MS")
        df = pd.DataFrame({
            "metric_name": ["actual_metric"] * 10,
            "date": dates,
            "value": list(range(10))
        })

        with pytest.raises(ValueError, match="指标 .* 不存在"):
            compute_ewma_by_metric(df, "non_existent_metric")

    def test_data_insufficient(self):
        """测试数据不足"""
        dates = pd.date_range("2023-01-01", periods=1, freq="MS")
        df = pd.DataFrame({
            "metric_name": ["test_metric"],
            "date": dates,
            "value": [42.0]
        })

        with pytest.raises(ValueError, match="数据不足"):
            compute_ewma_by_metric(df, "test_metric")

    def test_custom_date_value_columns(self):
        """测试自定义列名"""
        dates = pd.date_range("2023-01-01", periods=10, freq="MS")
        df = pd.DataFrame({
            "my_metric": ["my_metric"] * 10,
            "my_date": dates,
            "my_value": [10.0, 12.0, 11.0, 13.0, 15.0, 14.0, 16.0, 18.0, 17.0, 19.0]
        })

        result = compute_ewma_by_metric(
            df, "my_metric",
            date_col="my_date",
            value_col="my_value",
            metric_col="my_metric"
        )

        assert result.metric_name == "my_metric"
        assert len(result.ewma_values) == 10


class TestComputeEWMARecursive:
    """测试递归 EWMA 计算"""

    def test_matches_batch(self):
        """测试递归计算与批量计算结果一致"""
        values = np.array([10.0, 12.0, 11.0, 13.0, 15.0])
        lambda_ = 0.3

        ewma_batch, _ = compute_ewma(values, lambda_=lambda_)
        ewma_recursive = compute_ewma_recursive(values, lambda_=lambda_)

        np.testing.assert_allclose(ewma_batch, ewma_recursive, rtol=1e-9)

    def test_empty_input(self):
        """测试空输入"""
        result = compute_ewma_recursive(np.array([]))
        assert len(result) == 0


class TestVerifyEWMAMath:
    """测试 EWMA 数学性质验证"""

    def test_convergence(self):
        """测试收敛性验证"""
        result = verify_ewma_math(lambda_=0.3, n=100)

        assert result["lambda"] == 0.3
        assert result["n"] == 100
        assert result["infinite_weight_sum"] == pytest.approx(1 / 0.3, rel=1e-9)
        assert result["tail_weight"] == (0.7) ** 100
        assert result["is_converged"] is True

    def test_not_converged_small_n(self):
        """测试小 n 时未收敛"""
        result = verify_ewma_math(lambda_=0.9, n=3)

        # (1-0.9)^3 = 0.1^3 = 0.001，不太小，可能未收敛
        assert result["is_converged"] is False

    def test_invalid_lambda_verify(self):
        """测试无效 λ 的验证"""
        with pytest.raises(ValueError, match="lambda_ 必须在"):
            verify_ewma_math(lambda_=0, n=10)

        with pytest.raises(ValueError, match="lambda_ 必须在"):
            verify_ewma_math(lambda_=-0.5, n=10)


class TestEWMAParamsAndResult:
    """测试 EWMA 参数和结果数据类"""

    def test_ewma_params_immutable(self):
        """测试 EWMAParams 不可变"""
        params = EWMAParams(lambda_=0.3, initial_value=10.0, n_samples=10)

        with pytest.raises(AttributeError):
            params.lambda_ = 0.5

    def test_ewma_result_fields(self):
        """测试 EWMAResult 字段"""
        values = np.array([10.0, 12.0, 11.0])
        ewma, 收敛 = compute_ewma(values, lambda_=0.3)
        dates = np.array(["2023-01-01", "2023-02-01", "2023-03-01"], dtype="datetime64")
        params = EWMAParams(lambda_=0.3, initial_value=10.0, n_samples=3)

        result = EWMAResult(
            metric_name="test",
            ewma_values=ewma,
            dates=dates,
            original_values=values,
            params=params,
            收敛_check=收敛
        )

        assert result.metric_name == "test"
        assert len(result.ewma_values) == 3
        assert result.收敛_check is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])