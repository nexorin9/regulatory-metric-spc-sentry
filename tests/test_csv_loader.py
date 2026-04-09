"""
测试 CSV 加载器
"""

import pytest
import pandas as pd
import tempfile
import os
from pathlib import Path

# 导入被测模块
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))
from adapters.csv_loader import load_csv, load_csv_with_validation


class TestLoadCsv:
    """测试 load_csv 函数"""

    def test_normal_csv(self):
        """测试正常 CSV 文件"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("metric_name,date,value\n")
            f.write("剖宫产率,2024-01-01,45.5\n")
            f.write("剖宫产率,2024-02-01,44.8\n")
            f.write("剖宫产率,2024-03-01,43.2\n")
            temp_path = f.name

        try:
            df = load_csv(temp_path)
            assert len(df) == 3
            assert list(df.columns) == ["metric_name", "date", "value"]
            assert df["metric_name"].iloc[0] == "剖宫产率"
            assert df["value"].iloc[0] == 45.5
        finally:
            os.unlink(temp_path)

    def test_missing_columns(self):
        """测试缺少必要列"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("metric_name,date\n")
            f.write("剖宫产率,2024-01-01\n")
            temp_path = f.name

        try:
            with pytest.raises(ValueError, match="缺少必要列"):
                load_csv(temp_path)
        finally:
            os.unlink(temp_path)

    def test_invalid_date_format(self):
        """测试日期格式错误"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("metric_name,date,value\n")
            f.write("剖宫产率,2024/01/01,45.5\n")
            temp_path = f.name

        try:
            with pytest.raises(ValueError, match="日期格式错误"):
                load_csv(temp_path)
        finally:
            os.unlink(temp_path)

    def test_non_numeric_value(self):
        """测试非数值类型"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("metric_name,date,value\n")
            f.write("剖宫产率,2024-01-01,abc\n")
            temp_path = f.name

        try:
            with pytest.raises(ValueError, match="value 列必须为数值类型"):
                load_csv(temp_path)
        finally:
            os.unlink(temp_path)

    def test_file_not_found(self):
        """测试文件不存在"""
        with pytest.raises(FileNotFoundError):
            load_csv("/nonexistent/file.csv")

    def test_date_sorting(self):
        """测试日期排序（升序）"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("metric_name,date,value\n")
            f.write("剖宫产率,2024-03-01,43.2\n")
            f.write("剖宫产率,2024-01-01,45.5\n")
            f.write("剖宫产率,2024-02-01,44.8\n")
            temp_path = f.name

        try:
            df = load_csv(temp_path)
            assert df["date"].iloc[0] <= df["date"].iloc[1] <= df["date"].iloc[2]
        finally:
            os.unlink(temp_path)


class TestLoadCsvWithValidation:
    """测试 load_csv_with_validation 函数"""

    def test_min_rows_validation(self):
        """测试最少行数验证"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("metric_name,date,value\n")
            f.write("剖宫产率,2024-01-01,45.5\n")
            f.write("剖宫产率,2024-02-01,44.8\n")
            temp_path = f.name

        try:
            # 2 行 < 最少 3 行
            with pytest.raises(ValueError, match="数据行数不足"):
                load_csv_with_validation(temp_path, min_rows=3)
        finally:
            os.unlink(temp_path)

    def test_negative_value_rejection(self):
        """测试负值拒绝"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("metric_name,date,value\n")
            f.write("剖宫产率,2024-01-01,-5.0\n")
            f.write("剖宫产率,2024-02-01,44.8\n")
            f.write("剖宫产率,2024-03-01,43.2\n")
            temp_path = f.name

        try:
            with pytest.raises(ValueError, match="数据包含负值"):
                load_csv_with_validation(temp_path, allow_negative=False)
        finally:
            os.unlink(temp_path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
