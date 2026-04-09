"""
测试数据模拟生成器
"""

import pytest
import pandas as pd
import numpy as np
import tempfile
import os
from pathlib import Path

# 导入被测模块
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))
from adapters.data_simulator import (
    generate_time_series,
    generate_metric_data,
    generate_hospital_sample_data
)


class TestGenerateTimeSeries:
    """测试 generate_time_series 函数"""

    def test_basic_generation(self):
        """测试基本生成功能"""
        df = generate_time_series(
            start_date="2024-01-01",
            periods=12,
            base_value=50.0,
            std=2.0,
            seed=42
        )

        assert len(df) == 12
        assert "date" in df.columns
        assert "value" in df.columns
        assert list(df.columns) == ["date", "value"]

    def test_date_range(self):
        """测试日期范围正确"""
        df = generate_time_series(
            start_date="2024-01-01",
            periods=12,
            freq="MS",
            base_value=50.0,
            std=2.0,
            seed=42
        )

        # 检查日期递增
        dates = pd.to_datetime(df["date"])
        for i in range(1, len(dates)):
            assert dates.iloc[i] > dates.iloc[i-1]

    def test_value_distribution(self):
        """测试数值分布接近正态分布（统计检验）"""
        df = generate_time_series(
            start_date="2024-01-01",
            periods=1000,
            base_value=50.0,
            std=2.0,
            seed=42
        )

        # 均值应该在 base_value 附近
        assert 49.0 < df["value"].mean() < 51.0
        # 标准差应该在 std 附近
        assert 1.5 < df["value"].std() < 2.5

    def test_reproducibility_with_seed(self):
        """测试相同种子产生相同结果"""
        df1 = generate_time_series(
            start_date="2024-01-01",
            periods=12,
            base_value=50.0,
            std=2.0,
            seed=42
        )
        df2 = generate_time_series(
            start_date="2024-01-01",
            periods=12,
            base_value=50.0,
            std=2.0,
            seed=42
        )

        pd.testing.assert_frame_equal(df1, df2)

    def test_different_seed_produces_different_results(self):
        """测试不同种子产生不同结果"""
        df1 = generate_time_series(
            start_date="2024-01-01",
            periods=12,
            base_value=50.0,
            std=2.0,
            seed=42
        )
        df2 = generate_time_series(
            start_date="2024-01-01",
            periods=12,
            base_value=50.0,
            std=2.0,
            seed=43
        )

        assert not df1["value"].equals(df2["value"])

    def test_seasonal_component(self):
        """测试季节性波动"""
        # 使用固定的季节性振幅
        df = generate_time_series(
            start_date="2024-01-01",
            periods=24,  # 2年数据
            base_value=50.0,
            std=0.5,  # 小标准差以突出季节性
            seasonal_amplitude=0.2,  # 20% 振幅
            seed=42
        )

        # sin 函数周期为12个月，峰值在 4月(i=3, sin=1) 和 10月(i=9, sin=-1)
        # 谷值在 7月(i=6, sin=0)... 实际上：
        # i=0(1月): sin(0)=0
        # i=3(4月): sin(π/2)=1 → 最高偏移 +10
        # i=6(7月): sin(π)=0
        # i=9(10月): sin(3π/2)=-1 → 最低偏移 -10
        # 所以应该比较 4月 和 10月
        apr_vals = [df["value"].iloc[i] for i in [3, 15]]  # 两年4月
        oct_vals = [df["value"].iloc[i] for i in [9, 21]]  # 两年10月

        # 4月应该在10月之上（季节性正向偏移 vs 负向偏移）
        apr_mean = np.mean(apr_vals)
        oct_mean = np.mean(oct_vals)
        assert apr_mean > oct_mean + 5.0, f"季节性波动不明显: 4月均值{apr_mean}, 10月均值{oct_mean}"

    def test_trend_component(self):
        """测试趋势分量"""
        df = generate_time_series(
            start_date="2024-01-01",
            periods=12,
            base_value=50.0,
            std=0.5,  # 小标准差以突出趋势
            trend_slope=1.0,  # 每月增加1.0
            seed=42
        )

        # 首尾均值差异应该接近趋势效果
        first_half_mean = df["value"].iloc[:4].mean()
        last_half_mean = df["value"].iloc[-4:].mean()

        # 趋势斜率1.0，12期后应增加约11*1.0=11
        # 但考虑到首尾对比，首半部分应该明显低于后半部分
        assert last_half_mean > first_half_mean + 5.0, "趋势效果不明显"

    def test_anomaly_injection(self):
        """测试异常值注入"""
        df = generate_time_series(
            start_date="2024-01-01",
            periods=12,
            base_value=50.0,
            std=2.0,
            anomaly_periods=[5, 6, 7],
            anomaly_magnitude=5.0,
            seed=42
        )

        # 异常期的值应该明显偏离均值
        normal_vals = df["value"].iloc[:5].tolist() + df["value"].iloc[8:].tolist()
        anomaly_vals = df["value"].iloc[5:8].tolist()

        normal_mean = np.mean(normal_vals)
        # 异常值应该在正常均值的基础上偏移
        for val in anomaly_vals:
            assert abs(val - normal_mean) > 3.0, f"异常值 {val} 偏离不足"


class TestGenerateMetricData:
    """测试 generate_metric_data 函数"""

    def test_metric_name_column(self):
        """测试 metric_name 列正确"""
        df = generate_metric_data(
            metric_name="剖宫产率",
            start_date="2024-01-01",
            periods=12,
            base_value=50.0,
            std=2.0,
            seed=42
        )

        assert "metric_name" in df.columns
        assert "date" in df.columns
        assert "value" in df.columns
        assert df["metric_name"].iloc[0] == "剖宫产率"
        assert (df["metric_name"] == "剖宫产率").all()

    def test_column_order(self):
        """测试列顺序正确"""
        df = generate_metric_data(
            metric_name="测试指标",
            start_date="2024-01-01",
            periods=12,
            base_value=50.0,
            std=2.0,
            seed=42
        )

        assert list(df.columns) == ["metric_name", "date", "value"]

    def test_data_integrity(self):
        """测试数据完整性"""
        df = generate_metric_data(
            metric_name="测试指标",
            start_date="2024-01-01",
            periods=12,
            base_value=50.0,
            std=2.0,
            seed=42
        )

        assert len(df) == 12
        assert df["value"].notna().all()
        assert pd.api.types.is_datetime64_any_dtype(df["date"])


class TestGenerateHospitalSampleData:
    """测试 generate_hospital_sample_data 函数"""

    def test_output_directory_creation(self):
        """测试输出目录自动创建"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "samples")
            files = generate_hospital_sample_data(output_dir)

            assert os.path.exists(output_dir)
            assert len(files) == 4

    def test_generated_files_exist(self):
        """测试所有文件都已生成"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "samples")
            files = generate_hospital_sample_data(output_dir)

            for path in files.values():
                assert os.path.exists(path), f"文件不存在: {path}"

    def test_csv_content_structure(self):
        """测试 CSV 文件结构正确"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "samples")
            files = generate_hospital_sample_data(output_dir)

            for name, path in files.items():
                df = pd.read_csv(path)

                assert "metric_name" in df.columns
                assert "date" in df.columns
                assert "value" in df.columns
                assert list(df.columns) == ["metric_name", "date", "value"]

                # 日期格式正确
                try:
                    pd.to_datetime(df["date"])
                except Exception:
                    pytest.fail(f"日期格式错误 in {name}")

                # 值为数值
                assert pd.api.types.is_numeric_dtype(df["value"])

    def test_metric_names(self):
        """测试生成的指标名称正确"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "samples")
            files = generate_hospital_sample_data(output_dir)

            expected_names = {"剖宫产率", "抗菌药物使用强度", "院感发生率", "平均住院日"}
            generated_names = set(files.keys())

            assert generated_names == expected_names

    def test_data_range_reasonableness(self):
        """测试数据值在合理范围内"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "samples")
            files = generate_hospital_sample_data(output_dir)

            # 读取剖宫产率
            cs_df = pd.read_csv(files["剖宫产率"])
            assert (cs_df["value"] >= 0).all() and (cs_df["value"] <= 100).all(), "剖宫产率超出合理范围"

            # 读取院感发生率
            hai_df = pd.read_csv(files["院感发生率"])
            assert (hai_df["value"] >= 0).all() and (hai_df["value"] <= 10).all(), "院感发生率超出合理范围"

            # 读取平均住院日
            alos_df = pd.read_csv(files["平均住院日"])
            assert (alos_df["value"] >= 0).all() and (alos_df["value"] <= 30).all(), "平均住院日超出合理范围"

    def test_data_periods_count(self):
        """测试数据周期数量"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "samples")
            files = generate_hospital_sample_data(output_dir)

            # 2019-01 到 2025-12 = 84个月
            for name, path in files.items():
                df = pd.read_csv(path)
                assert len(df) == 84, f"{name} 数据周期数错误: 期望84, 实际{len(df)}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])