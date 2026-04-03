"""
医保风控规则反向推断 - 数据加载模块
支持 CSV/Excel 格式的结算记录加载
"""

import csv
import json
import ast
from pathlib import Path
from typing import List, Dict, Any, Optional, Union

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False

from .data_models import ClaimRecord, DenialFlag


class DataLoader:
    """数据加载器，支持 CSV 和 Excel 格式"""

    def __init__(self, filepath: Optional[str] = None):
        """
        初始化数据加载器

        Args:
            filepath: 数据文件路径（可选，后续 load 时指定）
        """
        self.filepath = filepath
        self.raw_data: List[Dict[str, Any]] = []

    def load_csv(self, filepath: Optional[str] = None) -> List[ClaimRecord]:
        """
        加载 CSV 文件

        Args:
            filepath: CSV 文件路径，若未指定则使用初始化时的路径

        Returns:
            ClaimRecord 列表
        """
        path = filepath or self.filepath
        if not path:
            raise ValueError("必须指定文件路径")

        records = []
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                self.raw_data.append(row)
                record = self._parse_row(row)
                if record:
                    records.append(record)

        return records

    def load_excel(self, filepath: Optional[str] = None, sheet_name: str = 0) -> List[ClaimRecord]:
        """
        加载 Excel 文件

        Args:
            filepath: Excel 文件路径，若未指定则使用初始化时的路径
            sheet_name: 工作表名称或索引

        Returns:
            ClaimRecord 列表
        """
        if not PANDAS_AVAILABLE:
            raise ImportError("需要安装 pandas 库来加载 Excel 文件: pip install pandas openpyxl")

        path = filepath or self.filepath
        if not path:
            raise ValueError("必须指定文件路径")

        df = pd.read_excel(path, sheet_name=sheet_name)
        records = []

        for _, row in df.iterrows():
            row_dict = row.to_dict()
            self.raw_data.append(row_dict)
            record = self._parse_row(row_dict)
            if record:
                records.append(record)

        return records

    def load(self, filepath: Optional[str] = None) -> List[ClaimRecord]:
        """
        自动识别文件格式并加载

        Args:
            filepath: 文件路径，若未指定则使用初始化时的路径

        Returns:
            ClaimRecord 列表
        """
        path = filepath or self.filepath
        if not path:
            raise ValueError("必须指定文件路径")

        suffix = Path(path).suffix.lower()
        if suffix in [".csv"]:
            return self.load_csv(path)
        elif suffix in [".xlsx", ".xls"]:
            return self.load_excel(path)
        else:
            raise ValueError(f"不支持的文件格式: {suffix}")

    def _parse_row(self, row: Union[Dict[str, Any], Any]) -> Optional[ClaimRecord]:
        """
        解析单行数据为 ClaimRecord

        Args:
            row: 原始行数据

        Returns:
            ClaimRecord 或 None（若解析失败）
        """
        try:
            # 处理 pandas Series 或 dict
            if hasattr(row, "to_dict"):
                row = row.to_dict()

            case_id = str(row.get("case_id", "")).strip()
            if not case_id:
                return None

            # 解析列表字段（存储为字符串的列表）
            diagnosis_codes = self._parse_list_field(row.get("diagnosis_codes", "[]"))
            surgery_codes = self._parse_list_field(row.get("surgery_codes", "[]"))
            billing_items = self._parse_list_field(row.get("billing_items", "[]"))
            denial_reason_codes = self._parse_list_field(row.get("denial_reason_codes", "[]"))

            # 解析数值字段
            total_amount = self._parse_float(row.get("total_amount", 0))
            item_count = self._parse_int(row.get("item_count", 0))

            # 解析拒付标志
            denial_flag_val = str(row.get("denial_flag", "0")).strip()
            denial_flag = DenialFlag.DENIED if denial_flag_val == "1" else DenialFlag.NORMAL

            # 解析日期字段
            admission_date = str(row.get("admission_date", "")).strip()
            discharge_date = str(row.get("discharge_date", "")).strip()

            record = ClaimRecord(
                case_id=case_id,
                diagnosis_codes=diagnosis_codes,
                surgery_codes=surgery_codes,
                billing_items=billing_items,
                total_amount=total_amount,
                item_count=item_count,
                denial_flag=denial_flag,
                denial_reason_codes=denial_reason_codes,
                department=str(row.get("department", "")).strip(),
                doctor_id=str(row.get("doctor_id", "")).strip(),
                admission_date=admission_date,
                discharge_date=discharge_date,
                insurance_type=str(row.get("insurance_type", "")).strip(),
            )

            return record

        except Exception as e:
            # 解析失败，返回 None
            print(f"解析行失败: {e}")
            return None

    def _parse_list_field(self, value: Any) -> List[str]:
        """
        解析列表字段，支持多种格式

        Args:
            value: 原始值（字符串形式的列表、实际列表等）

        Returns:
            字符串列表
        """
        if isinstance(value, list):
            return [str(item) for item in value]

        if isinstance(value, str):
            value = value.strip()
            if not value:
                return []

            # 尝试解析为 Python 列表
            try:
                parsed = ast.literal_eval(value)
                if isinstance(parsed, list):
                    return [str(item) for item in parsed]
            except (ValueError, SyntaxError):
                pass

            # 尝试解析为 JSON
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return [str(item) for item in parsed]
            except json.JSONDecodeError:
                pass

            # 逗号分隔格式
            if "," in value:
                return [item.strip() for item in value.split(",") if item.strip()]

        return []

    def _parse_float(self, value: Any) -> float:
        """解析浮点数"""
        try:
            return float(value)
        except (ValueError, TypeError):
            return 0.0

    def _parse_int(self, value: Any) -> int:
        """解析整数"""
        try:
            return int(float(value))
        except (ValueError, TypeError):
            return 0

    def get_raw_data(self) -> List[Dict[str, Any]]:
        """获取原始数据"""
        return self.raw_data.copy()

    def get_statistics(self, records: List[ClaimRecord]) -> Dict[str, Any]:
        """
        获取数据统计信息

        Args:
            records: ClaimRecord 列表

        Returns:
            统计信息字典
        """
        total = len(records)
        denied = sum(1 for r in records if r.denial_flag == DenialFlag.DENIED)
        normal = total - denied

        return {
            "total_records": total,
            "denied_records": denied,
            "normal_records": normal,
            "denial_rate": round(denied / total * 100, 2) if total > 0 else 0,
        }


def load_claims_from_file(filepath: str) -> List[ClaimRecord]:
    """
    便捷函数：从文件加载结算记录

    Args:
        filepath: 数据文件路径

    Returns:
        ClaimRecord 列表
    """
    loader = DataLoader()
    return loader.load(filepath)


if __name__ == "__main__":
    # 测试代码
    import sys
    from pathlib import Path

    # 尝试加载示例数据
    data_dir = Path(__file__).parent.parent / "data"
    csv_file = data_dir / "sample_claims.csv"

    if csv_file.exists():
        loader = DataLoader()
        records = loader.load_csv(str(csv_file))
        print(f"加载了 {len(records)} 条记录")

        stats = loader.get_statistics(records)
        print(f"统计信息: {stats}")
    else:
        print(f"示例数据文件不存在: {csv_file}")