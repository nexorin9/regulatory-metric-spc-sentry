"""
Test Control Limits Module - EWMA 控制限计算模块测试
"""

import pytest
import numpy as np
import sys
from pathlib import Path

# 添加 src/python 到路径以便导入
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))

from src.python.spc.control_limits import (
    compute_control_limits,
    apply_special_events,
    compute_control_limits_with_events,
    is_date_in_range,
    get_control_limit_str,
    ControlLimitParams,
    SpecialEvent,
    AdjustedControlLimits
)


class TestComputeControlLimits:
    """测试 compute_control_limits 函数"""

    def test_basic_calculation(self):
        """测试基本控制限计算"""
        # 已知数据：μ=50, σ=5, λ=0.3, k=3
        # variance_multiplier = sqrt(0.3/(2-0.3)) = sqrt(0.3/1.7) ≈ 0.420
        # UCL = 50 + 3*5*0.420 = 56.30
        # LCL = 50 - 3*5*0.420 = 43.70

        limits = compute_control_limits(
            mean=50.0, std=5.0, lambda_=0.3, k=3.0, metric_name="test"
        )

        assert isinstance(limits, ControlLimitParams)
        assert limits.metric_name == "test"
        assert limits.center_line == 50.0
        assert limits.sigma == 5.0
        assert limits.lambda_ == 0.3
        assert limits.k == 3.0
        # 验证 variance_multiplier
        expected_vm = np.sqrt(0.3 / (2 - 0.3))
        assert abs(limits.variance_multiplier - expected_vm) < 1e-6
        # 验证 UCL/LCL
        assert abs(limits.ucl - 56.30) < 0.01
        assert abs(limits.lcl - 43.70) < 0.01

    def test_different_k_values(self):
        """测试不同 k 值的控制限"""
        limits_k3 = compute_control_limits(50.0, 5.0, 0.3, k=3.0)
        limits_k25 = compute_control_limits(50.0, 5.0, 0.3, k=2.5)

        # k=3 时控制限范围更大
        range_k3 = limits_k3.ucl - limits_k3.lcl
        range_k25 = limits_k25.ucl - limits_k25.lcl
        assert range_k3 > range_k25
        assert abs(range_k3 / range_k25 - 3.0 / 2.5) < 0.01

    def test_different_lambda_values(self):
        """测试不同 λ 值的控制限宽度"""
        limits_l03 = compute_control_limits(50.0, 5.0, lambda_=0.3, k=3.0)
        limits_l01 = compute_control_limits(50.0, 5.0, lambda_=0.1, k=3.0)

        # λ 越小，控制限越窄（对近期数据越敏感）
        range_l03 = limits_l03.ucl - limits_l03.lcl
        range_l01 = limits_l01.ucl - limits_l01.lcl
        assert range_l01 < range_l03

    def test_zero_std_raises_error(self):
        """测试 std=0 时抛出异常"""
        with pytest.raises(ValueError, match="std 必须为正数"):
            compute_control_limits(50.0, 0.0, 0.3, k=3.0)

    def test_invalid_lambda_raises_error(self):
        """测试无效 λ 值抛出异常"""
        with pytest.raises(ValueError, match="lambda_ 必须在"):
            compute_control_limits(50.0, 5.0, lambda_=0.0, k=3.0)

        with pytest.raises(ValueError, match="lambda_ 必须在"):
            compute_control_limits(50.0, 5.0, lambda_=1.0, k=3.0)

        with pytest.raises(ValueError, match="lambda_ 必须在"):
            compute_control_limits(50.0, 5.0, lambda_=-0.1, k=3.0)


class TestSpecialEvents:
    """测试特殊事件功能"""

    def test_no_special_events(self):
        """测试无特殊事件时不调整控制限"""
        limits = compute_control_limits(50.0, 5.0, 0.3, k=3.0, metric_name="test")
        dates = np.array(["2024-01-01", "2024-06-01"])

        adjusted = apply_special_events(limits, dates, special_events=None)

        assert adjusted.adjusted_ucl == limits.ucl
        assert adjusted.adjusted_lcl == limits.lcl
        assert adjusted.active_events == []

    def test_event_not_in_range(self):
        """测试事件日期区间不包含数据时不调整"""
        limits = compute_control_limits(50.0, 5.0, 0.3, k=3.0, metric_name="test")
        dates = np.array(["2024-01-01", "2024-02-01", "2024-03-01"])  # 1-3月
        events = [
            SpecialEvent(name="疫情", start_date="2024-06-01", end_date="2024-08-31")
        ]

        adjusted = apply_special_events(limits, dates, events)

        assert adjusted.adjusted_ucl == limits.ucl
        assert adjusted.adjusted_lcl == limits.lcl
        assert adjusted.active_events == []

    def test_event_in_range_relaxes_limits(self):
        """测试事件日期区间包含数据时放宽控制限"""
        limits = compute_control_limits(50.0, 5.0, 0.3, k=3.0, metric_name="test")
        dates = np.array(["2024-01-01", "2024-07-15", "2024-12-01"])  # 7月在区间内
        events = [
            SpecialEvent(name="疫情封控", start_date="2024-06-01", end_date="2024-08-31", 放宽倍数=1.5)
        ]

        adjusted = apply_special_events(limits, dates, events)

        # 放宽1.5倍
        assert adjusted.adjusted_ucl > limits.ucl
        assert adjusted.adjusted_lcl < limits.lcl
        assert "疫情封控" in adjusted.active_events

    def test_multiple_events_max_relaxation(self):
        """测试多事件时使用最大放宽倍数"""
        limits = compute_control_limits(50.0, 5.0, 0.3, k=3.0, metric_name="test")
        dates = np.array(["2024-07-15"])
        events = [
            SpecialEvent(name="事件A", start_date="2024-01-01", end_date="2024-06-30", 放宽倍数=1.2),
            SpecialEvent(name="事件B", start_date="2024-07-01", end_date="2024-12-31", 放宽倍数=1.5),
        ]

        adjusted = apply_special_events(limits, dates, events)

        # 应使用1.5倍放宽
        assert "事件B" in adjusted.active_events


class TestIsDateInRange:
    """测试日期区间判断"""

    def test_datetime_objects(self):
        """测试 datetime 对象"""
        from datetime import datetime
        date = datetime(2024, 7, 15)
        assert is_date_in_range(date, datetime(2024, 6, 1), datetime(2024, 8, 31))
        assert not is_date_in_range(date, datetime(2024, 1, 1), datetime(2024, 3, 31))

    def test_string_dates(self):
        """测试字符串日期"""
        assert is_date_in_range("2024-07-15", "2024-06-01", "2024-08-31")
        assert not is_date_in_range("2024-07-15", "2024-01-01", "2024-03-31")

    def test_iso_format(self):
        """测试 ISO 格式日期"""
        assert is_date_in_range("2024-07-15T00:00:00", "2024-06-01", "2024-08-31")


class TestComputeControlLimitsWithEvents:
    """测试 compute_control_limits_with_events 函数"""

    def test_combined_calculation(self):
        """测试同时计算原始和调整后的控制限"""
        dates = np.array(["2024-01-01", "2024-07-15"])
        events = [
            SpecialEvent(name="特殊事件", start_date="2024-07-01", end_date="2024-09-30")
        ]

        limits, adjusted = compute_control_limits_with_events(
            mean=50.0, std=5.0, lambda_=0.3, dates=dates,
            k=3.0, metric_name="综合测试", special_events=events
        )

        assert isinstance(limits, ControlLimitParams)
        assert isinstance(adjusted, AdjustedControlLimits)
        assert limits.metric_name == "综合测试"
        assert adjusted.adjusted_ucl > limits.ucl


class TestGetControlLimitStr:
    """测试控制限可读字符串"""

    def test_string_output(self):
        """测试字符串输出格式"""
        limits = compute_control_limits(50.0, 5.0, 0.3, k=3.0, metric_name="输出测试")
        output = get_control_limit_str(limits)

        assert "输出测试" in output
        assert "UCL=" in output
        assert "LCL=" in output
        assert "CL=" in output or "center_line" in output.lower()
