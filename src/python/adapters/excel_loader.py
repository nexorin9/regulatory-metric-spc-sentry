"""
Excel Loader - 解析历史指标 Excel 文件
支持 .xlsx/.xls 格式，多 Sheet 读取和字段映射配置
"""

import pandas as pd
from pathlib import Path
from typing import Optional, Dict, List
import json


def load_excel(
    file_path: str,
    sheet_name: Optional[str] = None,
    field_mapping: Optional[Dict[str, str]] = None,
    date_format: str = "%Y-%m-%d"
) -> pd.DataFrame:
    """
    读取 Excel 文件，验证必要字段，返回 DataFrame

    Args:
        file_path: Excel 文件路径
        sheet_name: Sheet 名称，默认为第一个 Sheet
        field_mapping: 字段映射字典，键为标准字段名，值为实际列名
                       标准字段: metric_name, date, value
        date_format: 日期格式，默认为 YYYY-MM-DD

    Returns:
        pd.DataFrame: 包含 metric_name, date, value 三列

    Raises:
        FileNotFoundError: 文件不存在
        ValueError: 缺少必要列或数据类型错误
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Excel 文件不存在: {file_path}")

    # 验证文件扩展名
    suffix = path.suffix.lower()
    if suffix not in [".xlsx", ".xls"]:
        raise ValueError(f"不支持的 Excel 格式: {suffix}，仅支持 .xlsx 和 .xls")

    # 默认字段映射
    default_mapping = {
        "metric_name": "metric_name",
        "date": "date",
        "value": "value"
    }

    if field_mapping is None:
        field_mapping = default_mapping

    # 读取 Excel
    try:
        if sheet_name is None:
            df = pd.read_excel(file_path, engine="openpyxl" if suffix == ".xlsx" else None)
        else:
            df = pd.read_excel(file_path, sheet_name=sheet_name, engine="openpyxl" if suffix == ".xlsx" else None)
    except Exception as e:
        raise ValueError(f"读取 Excel 文件失败: {e}")

    actual_columns = set(df.columns)

    # 验证字段映射中指定的列是否存在
    for standard_name, actual_name in field_mapping.items():
        if actual_name not in actual_columns:
            raise ValueError(f"字段映射错误: 指定的列 '{actual_name}' 不存在于 Excel 中")

    # 重命名列为标准名称
    reverse_mapping = {v: k for k, v in field_mapping.items() if k != v}
    if reverse_mapping:
        df = df.rename(columns=reverse_mapping)

    # 检查标准列是否存在（应用映射后）
    required_columns = {"metric_name", "date", "value"}
    missing = required_columns - set(df.columns)
    if missing:
        raise ValueError(f"Excel 缺少必要列: {', '.join(missing)}")

    # 类型检查：date 列
    try:
        df["date"] = pd.to_datetime(df["date"], format=date_format)
    except Exception as e:
        raise ValueError(f"日期格式错误: {e}")

    # 类型检查：value 列
    if not pd.api.types.is_numeric_dtype(df["value"]):
        raise ValueError("value 列必须为数值类型")

    # 移除空值行（metric_name 或 value 为空）
    original_len = len(df)
    df = df.dropna(subset=["metric_name", "date", "value"])
    if len(df) < original_len:
        pass  # 静默移除空值行

    # 按日期升序排序
    df = df.sort_values("date").reset_index(drop=True)

    return df


def load_excel_with_validation(
    file_path: str,
    sheet_name: Optional[str] = None,
    field_mapping: Optional[Dict[str, str]] = None,
    date_format: str = "%Y-%m-%d",
    min_rows: int = 3,
    allow_negative: bool = True
) -> pd.DataFrame:
    """
    带额外验证的 Excel 加载器

    Args:
        file_path: Excel 文件路径
        sheet_name: Sheet 名称
        field_mapping: 字段映射
        date_format: 日期格式
        min_rows: 最少行数要求
        allow_negative: 是否允许负值

    Returns:
        pd.DataFrame

    Raises:
        ValueError: 验证失败
    """
    df = load_excel(file_path, sheet_name, field_mapping, date_format)

    if len(df) < min_rows:
        raise ValueError(f"数据行数不足，最少需要 {min_rows} 行")

    if not allow_negative and (df["value"] < 0).any():
        raise ValueError("数据包含负值，但 allow_negative=False")

    return df


def load_excel_with_config(
    file_path: str,
    config_path: str,
    sheet_name: Optional[str] = None
) -> pd.DataFrame:
    """
    从配置文件加载 Excel 文件

    Args:
        file_path: Excel 文件路径
        config_path: JSON 配置文件路径
        sheet_name: Sheet 名称（可覆盖配置）

    Returns:
        pd.DataFrame

    Raises:
        FileNotFoundError: 配置文件不存在
        json.JSONDecodeError: 配置格式错误
    """
    config_path_obj = Path(config_path)
    if not config_path_obj.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    field_mapping = config.get("field_mapping")
    date_format = config.get("date_format", "%Y-%m-%d")

    return load_excel(file_path, sheet_name, field_mapping, date_format)


def get_sheet_names(file_path: str) -> List[str]:
    """
    获取 Excel 文件的所有 Sheet 名称

    Args:
        file_path: Excel 文件路径

    Returns:
        List[str]: Sheet 名称列表

    Raises:
        FileNotFoundError: 文件不存在
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Excel 文件不存在: {file_path}")

    suffix = path.suffix.lower()
    if suffix not in [".xlsx", ".xls"]:
        raise ValueError(f"不支持的 Excel 格式: {suffix}，仅支持 .xlsx 和 .xls")

    xl_file = pd.ExcelFile(file_path, engine="openpyxl" if suffix == ".xlsx" else None)
    return xl_file.sheet_names


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        file_path = sys.argv[1]
        sheets = get_sheet_names(file_path)
        print(f"Sheet 列表: {sheets}")
        if len(sys.argv) > 2:
            sheet_name = sys.argv[2]
            df = load_excel(file_path, sheet_name=sheet_name)
        else:
            df = load_excel(file_path)
        print(f"成功加载 {len(df)} 行数据")
        print(df.head())