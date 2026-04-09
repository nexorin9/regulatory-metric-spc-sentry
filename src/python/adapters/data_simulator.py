"""
Data Simulator - 生成模拟历史指标数据
用于测试和演示，支持正态分布、季节性、趋势因素
"""

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple


def generate_time_series(
    start_date: str,
    periods: int,
    freq: str = "MS",
    base_value: float = 50.0,
    std: float = 2.0,
    seasonal_amplitude: float = 0.0,
    trend_slope: float = 0.0,
    anomaly_periods: Optional[List[int]] = None,
    anomaly_magnitude: float = 5.0,
    seed: Optional[int] = None
) -> pd.DataFrame:
    """
    生成带季节性、趋势和异常的时间序列数据

    Args:
        start_date: 起始日期 (YYYY-MM-DD)
        periods: 数据点数量
        freq: 频率 ('MS' 月度第一天, 'D' 每天)
        base_value: 基础均值 μ
        std: 标准差 σ
        seasonal_amplitude: 季节性振幅（相对于 base_value 的比例，0-1 之间）
        trend_slope: 趋势斜率（每月变化量）
        anomaly_periods: 异常期间的索引列表，如 [12, 13] 表示第12、13期异常
        anomaly_magnitude: 异常幅度（标准差的倍数）
        seed: 随机种子

    Returns:
        pd.DataFrame: 包含 date, value 列
    """
    if seed is not None:
        np.random.seed(seed)

    # 生成日期索引
    start = pd.to_datetime(start_date)
    if freq == "MS":
        dates = pd.date_range(start=start, periods=periods, freq=freq)
    else:
        dates = pd.date_range(start=start, periods=periods, freq=freq)

    # 生成基础值
    values = np.random.normal(base_value, std, periods)

    # 添加季节性波动（按月份的正弦波，振幅随时间变化）
    if seasonal_amplitude > 0:
        month_factor = 2 * np.pi / 12  # 12个月周期
        seasonal = seasonal_amplitude * base_value * np.sin(month_factor * np.arange(periods))
        values += seasonal

    # 添加趋势
    if trend_slope != 0:
        trend = trend_slope * np.arange(periods)
        values += trend

    # 注入异常值
    if anomaly_periods:
        for period in anomaly_periods:
            if 0 <= period < periods:
                values[period] += anomaly_magnitude * std * np.random.choice([-1, 1])

    df = pd.DataFrame({
        "date": dates,
        "value": values
    })

    return df


def generate_metric_data(
    metric_name: str,
    start_date: str,
    periods: int,
    base_value: float,
    std: float,
    seasonal_amplitude: float = 0.0,
    trend_slope: float = 0.0,
    anomaly_periods: Optional[List[int]] = None,
    anomaly_magnitude: float = 5.0,
    seed: Optional[int] = None
) -> pd.DataFrame:
    """
    生成单个指标的完整 DataFrame（包含 metric_name 列）

    Args:
        metric_name: 指标名称
        start_date: 起始日期
        periods: 数据点数量
        base_value: 基础均值 μ
        std: 标准差 σ
        seasonal_amplitude: 季节性振幅
        trend_slope: 趋势斜率
        anomaly_periods: 异常期间索引
        anomaly_magnitude: 异常幅度
        seed: 随机种子

    Returns:
        pd.DataFrame: 包含 metric_name, date, value 三列
    """
    df = generate_time_series(
        start_date=start_date,
        periods=periods,
        freq="MS",
        base_value=base_value,
        std=std,
        seasonal_amplitude=seasonal_amplitude,
        trend_slope=trend_slope,
        anomaly_periods=anomaly_periods,
        anomaly_magnitude=anomaly_magnitude,
        seed=seed
    )
    df.insert(0, "metric_name", metric_name)
    return df


def generate_hospital_sample_data(output_dir: str = "data/samples") -> Dict[str, str]:
    """
    生成贴近中国医院实情的样本数据

    生成4个指标：
    1. 剖宫产率（%）：2019-2026年月度数据，2024年政策收紧后有明显下降趋势
    2. 抗菌药物使用强度（DDD）：2021年专项整治后下降，2023年略有反弹
    3. 院感发生率（%）：正常波动±0.1%，2022年Q3有异常峰值（模拟疫情）
    4. 平均住院日（天）：长期缓慢下降趋势，2024年某月异常缩短（数据疑似操控）

    Args:
        output_dir: 输出目录路径

    Returns:
        Dict[str, str]: 指标名 -> 文件路径 的映射
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # 84个月 = 2019-01 到 2025-12（实际月份数据到2025-12）
    # 2026-01 到 2026-04 是最新数据
    periods = 84
    start_date = "2019-01-01"

    generated_files = {}

    # 1. 剖宫产率（%）：从约50%缓慢下降到40%（2024年政策收紧后下降明显）
    df_cs_rate = generate_metric_data(
        metric_name="剖宫产率",
        start_date=start_date,
        periods=periods,
        base_value=48.0,
        std=1.5,
        seasonal_amplitude=0.05,
        trend_slope=-0.15,  # 每月下降0.15%
        anomaly_periods=None,
        seed=42
    )
    # 2024年后加速下降（模拟政策效果）
    for i in range(60, 72):  # 2024-01 到 2024-12
        if i < len(df_cs_rate):
            df_cs_rate.iloc[i, df_cs_rate.columns.get_loc("value")] -= 2.0
    cs_path = output_path / "cesarean_section_rate.csv"
    df_cs_rate.to_csv(cs_path, index=False, encoding="utf-8")
    generated_files["剖宫产率"] = str(cs_path)

    # 2. 抗菌药物使用强度（DDD/百人天）：2021年专项整治后下降，2023年略有反弹
    df_ddd = generate_metric_data(
        metric_name="抗菌药物使用强度",
        start_date=start_date,
        periods=periods,
        base_value=45.0,
        std=3.0,
        seasonal_amplitude=0.08,
        trend_slope=-0.1,
        anomaly_periods=[24, 25, 26],  # 2021年Q1 专项整治期
        anomaly_magnitude=-3.0,  # 主动下降
        seed=43
    )
    # 2023年略有反弹
    for i in range(48, 54):  # 2023年
        if i < len(df_ddd):
            df_ddd.iloc[i, df_ddd.columns.get_loc("value")] += 1.5
    ddd_path = output_path / "antibiotic_ddd.csv"
    df_ddd.to_csv(ddd_path, index=False, encoding="utf-8")
    generated_files["抗菌药物使用强度"] = str(ddd_path)

    # 3. 院感发生率（%）：正常波动±0.1%，2022年Q3有异常峰值（模拟疫情）
    df_hai = generate_metric_data(
        metric_name="院感发生率",
        start_date=start_date,
        periods=periods,
        base_value=0.8,
        std=0.1,
        seasonal_amplitude=0.1,
        trend_slope=0.005,
        anomaly_periods=[42, 43, 44],  # 2022年Q3（7-9月）
        anomaly_magnitude=4.0,  # 约0.4%的峰值
        seed=44
    )
    hai_path = output_path / "hai_incidence_rate.csv"
    df_hai.to_csv(hai_path, index=False, encoding="utf-8")
    generated_files["院感发生率"] = str(hai_path)

    # 4. 平均住院日（天）：长期缓慢下降，2024年某月异常缩短（数据疑似操控）
    df_alos = generate_metric_data(
        metric_name="平均住院日",
        start_date=start_date,
        periods=periods,
        base_value=8.5,
        std=0.3,
        seasonal_amplitude=0.03,
        trend_slope=-0.03,  # 每月下降0.03天
        anomaly_periods=None,
        seed=45
    )
    # 2024年3月异常缩短（疑似数据操控）
    if 63 < len(df_alos):  # 2024-04
        df_alos.iloc[63, df_alos.columns.get_loc("value")] -= 1.5  # 异常缩短一天多
    alos_path = output_path / "average_length_of_stay.csv"
    df_alos.to_csv(alos_path, index=False, encoding="utf-8")
    generated_files["平均住院日"] = str(alos_path)

    return generated_files


if __name__ == "__main__":
    import sys

    output_dir = sys.argv[1] if len(sys.argv) > 1 else "data/samples"
    files = generate_hospital_sample_data(output_dir)

    print(f"已生成 {len(files)} 个样本数据文件：")
    for name, path in files.items():
        print(f"  - {name}: {path}")