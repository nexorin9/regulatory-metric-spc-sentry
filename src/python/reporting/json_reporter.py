"""
JSON Reporter Module - JSON 报告生成器
将 SPC 分析结果输出为结构化 JSON 文件，供 CLI 和 Web 使用
"""

import json
import math
from datetime import datetime
from typing import Optional, Dict, Any, Union
from pathlib import Path

from ..spc.spc_engine import SPCResult


def _sanitize_value(value: Any) -> Any:
    """
    清理值中的 NaN、Infinity 等无效 JSON 值

    Args:
        value: 任意值

    Returns:
        清理后的值（NaN → null, Infinity → null, -Infinity → null）
    """
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    elif isinstance(value, dict):
        return {k: _sanitize_value(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    elif isinstance(value, tuple):
        return [_sanitize_value(item) for item in value]
    elif isinstance(value, set):
        return [_sanitize_value(item) for item in value]
    return value


def _convert_numpy_types(obj: Any) -> Any:
    """
    递归转换 numpy 类型为 Python 原生类型

    Args:
        obj: 任意对象

    Returns:
        转换后的对象
    """
    import numpy as np
    import pandas as pd

    if isinstance(obj, dict):
        return {k: _convert_numpy_types(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_convert_numpy_types(item) for item in obj]
    elif isinstance(obj, tuple):
        return tuple(_convert_numpy_types(item) for item in obj)
    elif isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        float_val = float(obj)
        if math.isnan(float_val) or math.isinf(float_val):
            return None
        return float_val
    elif isinstance(obj, np.ndarray):
        return [_convert_numpy_types(item) for item in obj.tolist()]
    elif isinstance(obj, pd.Timestamp):
        return str(obj)
    elif isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    return obj


def generate_report(
    spc_result: SPCResult,
    include_metadata: bool = True,
    pretty: bool = True
) -> str:
    """
    生成 JSON 报告字符串

    Args:
        spc_result: SPC 分析结果
        include_metadata: 是否包含元数据（生成时间、版本等）
        pretty: 是否格式化输出（缩进）

    Returns:
        str: JSON 格式的报告字符串
    """
    # 转换为字典
    report_dict = spc_result.to_dict()

    # 转换 numpy/pandas 类型
    report_dict = _convert_numpy_types(report_dict)

    # 清理 NaN/Infinity 值
    report_dict = _sanitize_value(report_dict)

    # 添加元数据
    if include_metadata:
        report_dict["metadata"] = {
            "generated_at": datetime.now().isoformat(),
            "version": "1.0.0",
            "generator": "regulatory-metric-spc-sentry"
        }

    # 序列化
    if pretty:
        return json.dumps(report_dict, ensure_ascii=False, indent=2)
    else:
        return json.dumps(report_dict, ensure_ascii=False, separators=(',', ':'))


def write_report(
    spc_result: SPCResult,
    output_path: Union[str, Path],
    include_metadata: bool = True,
    pretty: bool = True
) -> None:
    """
    将 JSON 报告写入文件

    Args:
        spc_result: SPC 分析结果
        output_path: 输出文件路径
        include_metadata: 是否包含元数据
        pretty: 是否格式化输出
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    report_str = generate_report(spc_result, include_metadata=include_metadata, pretty=pretty)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(report_str)


def print_report(spc_result: SPCResult, include_metadata: bool = True) -> None:
    """
    将 JSON 报告打印到标准输出

    Args:
        spc_result: SPC 分析结果
        include_metadata: 是否包含元数据
    """
    report_str = generate_report(spc_result, include_metadata=include_metadata, pretty=True)
    print(report_str)


class JSONReporter:
    """JSON 报告生成器类"""

    def __init__(
        self,
        include_metadata: bool = True,
        pretty: bool = True
    ):
        """
        初始化 JSONReporter

        Args:
            include_metadata: 是否包含元数据
            pretty: 是否格式化输出
        """
        self.include_metadata = include_metadata
        self.pretty = pretty

    def generate(self, spc_result: SPCResult) -> str:
        """生成 JSON 报告字符串"""
        return generate_report(spc_result, self.include_metadata, self.pretty)

    def write(self, spc_result: SPCResult, output_path: Union[str, Path]) -> None:
        """写入 JSON 报告到文件"""
        write_report(spc_result, output_path, self.include_metadata, self.pretty)

    def print(self, spc_result: SPCResult) -> None:
        """打印 JSON 报告到标准输出"""
        print_report(spc_result, self.include_metadata)


if __name__ == "__main__":
    # 演示：使用模拟数据生成 JSON 报告
    import sys
    import numpy as np
    import pandas as pd

    # 添加 src/python 到路径
    sys.path.insert(0, str(Path(__file__).parent.parent))

    from src.python.spc.spc_engine import run_spc

    # 创建模拟数据
    np.random.seed(42)
    dates = pd.date_range("2023-01-01", periods=24, freq="MS")
    values = np.random.normal(50.0, 5.0, 24).tolist()

    # 添加一个异常点
    values[20] = 75.0

    df = pd.DataFrame({
        "metric_name": "测试指标",
        "date": dates,
        "value": values
    })

    # 运行 SPC 分析
    print("运行 SPC 分析...")
    result = run_spc(df)

    # 生成 JSON 报告
    print("\n生成 JSON 报告...")
    reporter = JSONReporter(include_metadata=True, pretty=True)
    report_str = reporter.generate(result)

    print(report_str)

    # 写入文件演示
    output_path = Path(__file__).parent.parent.parent.parent / "data" / "output" / "demo_report.json"
    print(f"\n写入文件: {output_path}")
    reporter.write(result, output_path)
    print("完成!")