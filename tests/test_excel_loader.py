"""
测试 Excel 加载器
"""

import pytest
import pandas as pd
import tempfile
import os
from pathlib import Path
import json

# 导入被测模块
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))
from adapters.excel_loader import (
    load_excel,
    load_excel_with_validation,
    load_excel_with_config,
    get_sheet_names
)


class TestLoadExcel:
    """测试 load_excel 函数"""

    def test_normal_xlsx(self):
        """测试正常 xlsx 文件"""
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            # 创建测试数据
            df = pd.DataFrame({
                "metric_name": ["剖宫产率", "剖宫产率", "剖宫产率"],
                "date": ["2024-01-01", "2024-02-01", "2024-03-01"],
                "value": [45.5, 44.8, 43.2]
            })
            df.to_excel(temp_path, index=False, engine="openpyxl")

            result = load_excel(temp_path)
            assert len(result) == 3
            assert list(result.columns) == ["metric_name", "date", "value"]
            assert result["metric_name"].iloc[0] == "剖宫产率"
            assert result["value"].iloc[0] == 45.5
        finally:
            os.unlink(temp_path)

    def test_missing_columns(self):
        """测试缺少必要列"""
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            df = pd.DataFrame({
                "metric_name": ["剖宫产率"],
                "date": ["2024-01-01"]
            })
            df.to_excel(temp_path, index=False, engine="openpyxl")

            with pytest.raises(ValueError, match="缺少必要列|字段映射错误"):
                load_excel(temp_path)
        finally:
            os.unlink(temp_path)

    def test_invalid_date_format(self):
        """测试日期格式错误"""
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            df = pd.DataFrame({
                "metric_name": ["剖宫产率"],
                "date": ["2024/01/01"],
                "value": [45.5]
            })
            df.to_excel(temp_path, index=False, engine="openpyxl")

            with pytest.raises(ValueError, match="日期格式错误"):
                load_excel(temp_path)
        finally:
            os.unlink(temp_path)

    def test_non_numeric_value(self):
        """测试非数值类型"""
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            df = pd.DataFrame({
                "metric_name": ["剖宫产率"],
                "date": ["2024-01-01"],
                "value": ["abc"]
            })
            df.to_excel(temp_path, index=False, engine="openpyxl")

            with pytest.raises(ValueError, match="value 列必须为数值类型"):
                load_excel(temp_path)
        finally:
            os.unlink(temp_path)

    def test_file_not_found(self):
        """测试文件不存在"""
        with pytest.raises(FileNotFoundError):
            load_excel("/nonexistent/file.xlsx")

    def test_date_sorting(self):
        """测试日期排序（升序）"""
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            df = pd.DataFrame({
                "metric_name": ["剖宫产率", "剖宫产率", "剖宫产率"],
                "date": ["2024-03-01", "2024-01-01", "2024-02-01"],
                "value": [43.2, 45.5, 44.8]
            })
            df.to_excel(temp_path, index=False, engine="openpyxl")

            result = load_excel(temp_path)
            assert result["date"].iloc[0] <= result["date"].iloc[1] <= result["date"].iloc[2]
        finally:
            os.unlink(temp_path)

    def test_specify_sheet(self):
        """测试指定 Sheet 名称"""
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            # 创建多 Sheet Excel
            with pd.ExcelWriter(temp_path, engine="openpyxl") as writer:
                df1 = pd.DataFrame({
                    "metric_name": ["指标A"],
                    "date": ["2024-01-01"],
                    "value": [10.0]
                })
                df1.to_excel(writer, sheet_name="Sheet1", index=False)

                df2 = pd.DataFrame({
                    "metric_name": ["指标B"],
                    "date": ["2024-01-01"],
                    "value": [20.0]
                })
                df2.to_excel(writer, sheet_name="Sheet2", index=False)

            # 只读取 Sheet2
            result = load_excel(temp_path, sheet_name="Sheet2")
            assert len(result) == 1
            assert result["metric_name"].iloc[0] == "指标B"
        finally:
            os.unlink(temp_path)

    def test_field_mapping(self):
        """测试字段映射"""
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            # 创建列名不同的 Excel
            df = pd.DataFrame({
                "指标名称": ["剖宫产率", "剖宫产率"],
                "统计日期": ["2024-01-01", "2024-02-01"],
                "数值": [45.5, 44.8]
            })
            df.to_excel(temp_path, index=False, engine="openpyxl")

            field_mapping = {
                "metric_name": "指标名称",
                "date": "统计日期",
                "value": "数值"
            }
            result = load_excel(temp_path, field_mapping=field_mapping)
            assert list(result.columns) == ["metric_name", "date", "value"]
            assert result["metric_name"].iloc[0] == "剖宫产率"
        finally:
            os.unlink(temp_path)

    def test_unsupported_format(self):
        """测试不支持的文件格式"""
        with tempfile.NamedTemporaryFile(suffix='.csv', delete=False) as f:
            temp_path = f.name
            f.write(b"metric_name,date,value\n")

        try:
            with pytest.raises(ValueError, match="不支持的 Excel 格式"):
                load_excel(temp_path)
        finally:
            os.unlink(temp_path)


class TestLoadExcelWithValidation:
    """测试 load_excel_with_validation 函数"""

    def test_min_rows_validation(self):
        """测试最少行数验证"""
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            df = pd.DataFrame({
                "metric_name": ["剖宫产率", "剖宫产率"],
                "date": ["2024-01-01", "2024-02-01"],
                "value": [45.5, 44.8]
            })
            df.to_excel(temp_path, index=False, engine="openpyxl")

            # 2 行 < 最少 3 行
            with pytest.raises(ValueError, match="数据行数不足"):
                load_excel_with_validation(temp_path, min_rows=3)
        finally:
            os.unlink(temp_path)

    def test_negative_value_rejection(self):
        """测试负值拒绝"""
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            df = pd.DataFrame({
                "metric_name": ["剖宫产率", "剖宫产率", "剖宫产率"],
                "date": ["2024-01-01", "2024-02-01", "2024-03-01"],
                "value": [-5.0, 44.8, 43.2]
            })
            df.to_excel(temp_path, index=False, engine="openpyxl")

            with pytest.raises(ValueError, match="数据包含负值"):
                load_excel_with_validation(temp_path, allow_negative=False)
        finally:
            os.unlink(temp_path)


class TestLoadExcelWithConfig:
    """测试 load_excel_with_config 函数"""

    def test_config_file(self):
        """测试从配置文件加载"""
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        with tempfile.NamedTemporaryFile(suffix='.json', delete=False) as cf:
            config_path = cf.name

        try:
            # 创建 Excel
            df = pd.DataFrame({
                "指标名称": ["剖宫产率", "剖宫产率"],
                "统计日期": ["2024-01-01", "2024-02-01"],
                "数值": [45.5, 44.8]
            })
            df.to_excel(temp_path, index=False, engine="openpyxl")

            # 创建配置文件
            config = {
                "field_mapping": {
                    "metric_name": "指标名称",
                    "date": "统计日期",
                    "value": "数值"
                },
                "date_format": "%Y-%m-%d"
            }
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(config, f)

            result = load_excel_with_config(temp_path, config_path)
            assert list(result.columns) == ["metric_name", "date", "value"]
        finally:
            os.unlink(temp_path)
            os.unlink(config_path)

    def test_config_file_not_found(self):
        """测试配置文件不存在"""
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            with pytest.raises(FileNotFoundError):
                load_excel_with_config(temp_path, "/nonexistent/config.json")
        finally:
            os.unlink(temp_path)


class TestGetSheetNames:
    """测试 get_sheet_names 函数"""

    def test_get_sheet_names(self):
        """测试获取 Sheet 名称列表"""
        import gc
        temp_path = tempfile.mktemp(suffix='.xlsx')

        try:
            writer = pd.ExcelWriter(temp_path, engine="openpyxl")
            df = pd.DataFrame({"a": [1]})
            df.to_excel(writer, sheet_name="指标1", index=False)
            df.to_excel(writer, sheet_name="指标2", index=False)
            df.to_excel(writer, sheet_name="Sheet3", index=False)
            writer.close()
            del writer
            gc.collect()

            sheets = get_sheet_names(temp_path)
            assert "指标1" in sheets
            assert "指标2" in sheets
            assert "Sheet3" in sheets
        finally:
            try:
                os.unlink(temp_path)
            except PermissionError:
                gc.collect()
                try:
                    os.unlink(temp_path)
                except PermissionError:
                    pass


if __name__ == "__main__":
    pytest.main([__file__, "-v"])