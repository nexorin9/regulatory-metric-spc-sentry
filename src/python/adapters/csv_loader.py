"""
CSV Loader - 解析历史指标 CSV 文件
列：指标名(metric_name)、日期(date)、数值(value)
"""

import pandas as pd
from pathlib import Path
from typing import Optional


def load_csv(file_path: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """
    读取 CSV 文件，验证必要列，返回 DataFrame

    Args:
        file_path: CSV 文件路径
        date_format: 日期格式，默认为 YYYY-MM-DD

    Returns:
        pd.DataFrame: 包含 metric_name, date, value 三列

    Raises:
        FileNotFoundError: 文件不存在
        ValueError: 缺少必要列或数据类型错误
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV 文件不存在: {file_path}")

    # 读取 CSV
    df = pd.read_csv(file_path)

    # 检查必要列
    required_columns = {"metric_name", "date", "value"}
    missing = required_columns - set(df.columns)
    if missing:
        raise ValueError(f"CSV 缺少必要列: {', '.join(missing)}")

    # 类型检查：date 列
    try:
        df["date"] = pd.to_datetime(df["date"], format=date_format)
    except Exception as e:
        raise ValueError(f"日期格式错误: {e}")

    # 类型检查：value 列
    if not pd.api.types.is_numeric_dtype(df["value"]):
        raise ValueError("value 列必须为数值类型")

    # 按日期升序排序
    df = df.sort_values("date").reset_index(drop=True)

    return df


def load_csv_with_validation(
    file_path: str,
    date_format: str = "%Y-%m-%d",
    min_rows: int = 3,
    allow_negative: bool = True
) -> pd.DataFrame:
    """
    带额外验证的 CSV 加载器

    Args:
        file_path: CSV 文件路径
        date_format: 日期格式
        min_rows: 最少行数要求
        allow_negative: 是否允许负值

    Returns:
        pd.DataFrame

    Raises:
        ValueError: 验证失败
    """
    df = load_csv(file_path, date_format)

    if len(df) < min_rows:
        raise ValueError(f"数据行数不足，最少需要 {min_rows} 行")

    if not allow_negative and (df["value"] < 0).any():
        raise ValueError("数据包含负值，但 allow_negative=False")

    return df


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        df = load_csv(sys.argv[1])
        print(f"成功加载 {len(df)} 行数据")
        print(df.head())
