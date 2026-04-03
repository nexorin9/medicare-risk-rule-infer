"""
医保风控规则反向推断 - 数据预处理模块
实现数据清洗和字段归一化功能
"""

import re
from typing import List, Dict, Any, Optional, Set, Tuple
from collections import Counter

from .data_models import ClaimRecord, DenialFlag


class DataPreprocessor:
    """数据预处理器"""

    # ICD-10 编码常用前缀映射（简化版）
    ICD10_PREFIX_MAP = {
        "I": "I",  # 循环系统疾病
        "E": "E",  # 内分泌、营养和代谢疾病
        "J": "J",  # 呼吸系统疾病
        "K": "K",  # 消化系统疾病
        "M": "M",  # 肌肉骨骼系统和结缔组织疾病
        "N": "N",  # 泌尿生殖系统疾病
        "G": "G",  # 神经系统疾病
        "D": "D",  # 血液及造血器官疾病
        "C": "C",  # 恶性肿瘤
        "R": "R",  # 症状、体征和异常临床和实验室结果
    }

    # 计费项目编码前缀（ATC 编码分类）
    BILLING_CATEGORY_MAP = {
        "A": "A - 消化道和代谢类药物",
        "B": "B - 血液和造血器官类药物",
        "C": "C - 心血管系统类药物",
        "D": "D - 皮肤病用药",
        "G": "G - 泌尿生殖系统和性激素类药物",
        "H": "H - 系统性激素类药物",
        "J": "J - 抗感染类药物",
        "L": "L - 抗肿瘤和免疫调节剂",
        "M": "M - 肌肉骨骼系统类药物",
        "N": "N - 神经系统类药物",
        "P": "P - 抗寄生虫药",
        "R": "R - 呼吸系统类药物",
        "S": "S - 感觉器官类药物",
        "V": "V - 杂类药物",
    }

    def __init__(self):
        """初始化预处理器"""
        self.icd10_standards: Dict[str, str] = {}  # ICD编码标准化映射
        self.billing_standards: Dict[str, str] = {}  # 计费项目标准化映射
        self.department_mapping: Dict[str, str] = {}  # 科室名称标准化映射
        self.insurance_mapping: Dict[str, str] = {}  # 医保类型标准化映射

        self._init_default_mappings()

    def _init_default_mappings(self):
        """初始化默认映射表"""
        # 科室标准化映射
        self.department_mapping = {
            "内分泌科": "内分泌科",
            "内分泌": "内分泌科",
            "普外科": "普外科",
            "外科": "普外科",
            "消化内科": "消化内科",
            "消化科": "消化内科",
            "呼吸内科": "呼吸内科",
            "呼吸科": "呼吸内科",
            "心内科": "心内科",
            "心血管科": "心内科",
            "神经内科": "神经内科",
            "神内科": "神经内科",
            "骨科": "骨科",
            "肾内科": "肾内科",
            "泌尿内科": "肾内科",
            "感染科": "感染科",
            "传染科": "感染科",
            "肝胆外科": "肝胆外科",
            "肝胆科": "肝胆外科",
        }

        # 医保类型标准化映射
        self.insurance_mapping = {
            "城镇职工基本医疗保险": "城镇职工基本医疗保险",
            "职工医保": "城镇职工基本医疗保险",
            "城职": "城镇职工基本医疗保险",
            "城乡居民基本医疗保险": "城乡居民基本医疗保险",
            "居民医保": "城乡居民基本医疗保险",
            "城乡": "城乡居民基本医疗保险",
            "新农合": "城乡居民基本医疗保险",
            "新型农村合作医疗": "城乡居民基本医疗保险",
        }

    def preprocess(self, records: List[ClaimRecord]) -> List[ClaimRecord]:
        """
        预处理结算记录列表

        Args:
            records: 原始 ClaimRecord 列表

        Returns:
            预处理后的 ClaimRecord 列表
        """
        processed_records = []

        for record in records:
            try:
                processed = self.preprocess_record(record)
                if processed:
                    processed_records.append(processed)
            except Exception as e:
                print(f"预处理记录 {record.case_id} 失败: {e}")

        return processed_records

    def preprocess_record(self, record: ClaimRecord) -> Optional[ClaimRecord]:
        """
        预处理单条结算记录

        Args:
            record: 原始记录

        Returns:
            预处理后的记录，若处理失败则返回 None
        """
        if not record.case_id:
            return None

        # 数据清洗
        cleaned_department = self.clean_department(record.department)
        cleaned_insurance = self.clean_insurance_type(record.insurance_type)

        # 字段归一化
        normalized_diagnosis = self.normalize_icd_codes(record.diagnosis_codes)
        normalized_surgery = self.normalize_surgery_codes(record.surgery_codes)
        normalized_billing = self.normalize_billing_items(record.billing_items)

        # 更新记录
        record.department = cleaned_department
        record.insurance_type = cleaned_insurance
        record.diagnosis_codes = normalized_diagnosis
        record.surgery_codes = normalized_surgery
        record.billing_items = normalized_billing

        return record

    def clean_department(self, department: str) -> str:
        """
        清洗科室名称

        Args:
            department: 原始科室名称

        Returns:
            标准化后的科室名称
        """
        department = str(department).strip()
        if not department:
            return "未知科室"

        # 精确匹配
        if department in self.department_mapping:
            return self.department_mapping[department]

        # 模糊匹配
        for key, value in self.department_mapping.items():
            if key in department or department in key:
                return value

        return department

    def clean_insurance_type(self, insurance_type: str) -> str:
        """
        清洗医保类型

        Args:
            insurance_type: 原始医保类型

        Returns:
            标准化后的医保类型
        """
        insurance_type = str(insurance_type).strip()
        if not insurance_type:
            return "未知医保"

        # 精确匹配
        if insurance_type in self.insurance_mapping:
            return self.insurance_mapping[insurance_type]

        # 模糊匹配
        for key, value in self.insurance_mapping.items():
            if key in insurance_type or insurance_type in key:
                return value

        return insurance_type

    def normalize_icd_codes(self, codes: List[str]) -> List[str]:
        """
        标准化 ICD 编码

        Args:
            codes: 原始 ICD 编码列表

        Returns:
            标准化后的编码列表
        """
        normalized = []

        for code in codes:
            code = str(code).strip().upper()
            if not code:
                continue

            # 移除常见分隔符
            code = code.replace(".", "").replace("-", "")

            # 验证是否为有效的 ICD-10 编码格式（字母 + 数字）
            if self._is_valid_icd10(code):
                # 保留标准格式（带点分隔）
                formatted = self._format_icd10(code)
                normalized.append(formatted)
            else:
                # 无效编码仍保留原始值
                normalized.append(code)

        return normalized

    def _is_valid_icd10(self, code: str) -> bool:
        """
        检查是否为有效的 ICD-10 编码

        Args:
            code: 编码字符串

        Returns:
            是否有效
        """
        if not code:
            return False

        # ICD-10 编码格式：字母 + 数字组合
        pattern = r"^[A-Z]\d{2}(\.\d{1,4})?$"
        return bool(re.match(pattern, code))

    def _format_icd10(self, code: str) -> str:
        """
        格式化 ICD-10 编码为标准格式

        Args:
            code: 原始编码

        Returns:
            格式化后的编码（如 I10 -> I10, I10.0 -> I10.0）
        """
        # 移除所有分隔符
        code = code.replace(".", "").replace("-", "")

        if len(code) >= 3:
            # 添加点分隔符（第二位后）
            return f"{code[0]}{code[1:]}"
        return code

    def normalize_surgery_codes(self, codes: List[str]) -> List[str]:
        """
        标准化手术操作编码

        Args:
            codes: 原始手术编码列表

        Returns:
            标准化后的编码列表
        """
        normalized = []

        for code in codes:
            code = str(code).strip()
            if not code:
                continue

            # 手术编码格式：数字 + . + 数字（如 47.0100）
            # 标准化为纯数字形式
            code = code.replace(".0", ".").rstrip("0").rstrip(".")

            if code:
                normalized.append(code)

        return normalized

    def normalize_billing_items(self, items: List[str]) -> List[str]:
        """
        标准化计费项目编码

        Args:
            items: 原始计费项目列表

        Returns:
            标准化后的计费项目列表
        """
        normalized = []

        for item in items:
            item = str(item).strip()
            if not item:
                continue

            # ATC 编码格式：字母 + 数字组合（如 C10AA01）
            # 转为大写
            item = item.upper()
            normalized.append(item)

        return normalized

    def get_billing_categories(self, codes: List[str]) -> List[str]:
        """
        获取计费项目的分类

        Args:
            codes: 计费项目编码列表

        Returns:
            分类描述列表
        """
        categories = []

        for code in codes:
            if code and code[0] in self.BILLING_CATEGORY_MAP:
                categories.append(self.BILLING_CATEGORY_MAP[code[0]])

        return list(set(categories))

    def detect_anomalies(self, records: List[ClaimRecord]) -> List[Dict[str, Any]]:
        """
        检测数据异常

        Args:
            records: ClaimRecord 列表

        Returns:
            异常记录列表
        """
        anomalies = []

        for record in records:
            record_anomalies = []

            # 检测金额异常
            if record.total_amount <= 0:
                record_anomalies.append("金额异常：总金额 <= 0")

            if record.total_amount > 100000:
                record_anomalies.append("金额异常：总金额 > 100000")

            # 检测项目数量异常
            if record.item_count <= 0:
                record_anomalies.append("项目数量异常：项目数 <= 0")

            # 检测诊断编码为空
            if not record.diagnosis_codes:
                record_anomalies.append("诊断编码缺失")

            # 检测日期异常
            if record.admission_date and record.discharge_date:
                if record.admission_date > record.discharge_date:
                    record_anomalies.append("日期异常：入院日期 > 出院日期")

            # 检测计费项目与诊断不匹配（高风险检测）
            if self._has_high_risk_billing_pattern(record):
                record_anomalies.append("高风险计费模式")

            if record_anomalies:
                anomalies.append({
                    "case_id": record.case_id,
                    "anomalies": record_anomalies,
                })

        return anomalies

    def _has_high_risk_billing_pattern(self, record: ClaimRecord) -> bool:
        """
        检测高风险计费模式

        Args:
            record: 结算记录

        Returns:
            是否为高风险
        """
        # 高风险：计费项目数远大于项目数量
        if record.item_count > 0 and len(record.billing_items) > record.item_count * 2:
            return True

        # 高风险：金额与项目数不匹配
        if record.item_count > 0:
            avg_per_item = record.total_amount / record.item_count
            if avg_per_item > 5000:  # 单项超过 5000 元
                return True

        return False

    def compute_field_distribution(
        self, records: List[ClaimRecord], field: str
    ) -> Dict[str, int]:
        """
        计算字段分布

        Args:
            records: ClaimRecord 列表
            field: 字段名

        Returns:
            字段值 -> 频次 的字典
        """
        counter = Counter()

        for record in records:
            if field == "diagnosis_codes":
                for code in record.diagnosis_codes:
                    counter[code] += 1
            elif field == "surgery_codes":
                for code in record.surgery_codes:
                    counter[code] += 1
            elif field == "billing_items":
                for item in record.billing_items:
                    counter[item] += 1
            elif field == "department":
                counter[record.department] += 1
            elif field == "insurance_type":
                counter[record.insurance_type] += 1
            elif field == "denial_reason_codes":
                for code in record.denial_reason_codes:
                    counter[code] += 1

        return dict(counter)

    def get_denial_patterns(
        self, records: List[ClaimRecord]
    ) -> Dict[str, Dict[str, int]]:
        """
        获取拒付模式统计

        Args:
            records: ClaimRecord 列表

        Returns:
            各维度的拒付统计
        """
        patterns = {
            "by_department": {},
            "by_insurance": {},
            "by_diagnosis_prefix": {},
            "by_billing_category": {},
        }

        denied_records = [r for r in records if r.denial_flag == DenialFlag.DENIED]

        # 按科室统计
        dept_counter = Counter(r.department for r in denied_records)
        patterns["by_department"] = dict(dept_counter)

        # 按医保类型统计
        ins_counter = Counter(r.insurance_type for r in denied_records)
        patterns["by_insurance"] = dict(ins_counter)

        # 按诊断编码前缀统计
        diag_prefixes = []
        for r in denied_records:
            for code in r.diagnosis_codes:
                if code:
                    diag_prefixes.append(code[0] if len(code) >= 1 else code)
        diag_counter = Counter(diag_prefixes)
        patterns["by_diagnosis_prefix"] = dict(diag_counter)

        # 按计费类别统计
        billing_cats = []
        for r in denied_records:
            cats = self.get_billing_categories(r.billing_items)
            billing_cats.extend(cats)
        cat_counter = Counter(billing_cats)
        patterns["by_billing_category"] = dict(cat_counter)

        return patterns


def preprocess_records(records: List[ClaimRecord]) -> List[ClaimRecord]:
    """
    便捷函数：预处理结算记录

    Args:
        records: 原始记录列表

    Returns:
        预处理后的记录列表
    """
    preprocessor = DataPreprocessor()
    return preprocessor.preprocess(records)


if __name__ == "__main__":
    # 测试代码
    from data_loader import DataLoader
    from pathlib import Path

    data_dir = Path(__file__).parent.parent / "data"
    csv_file = data_dir / "sample_claims.csv"

    if csv_file.exists():
        loader = DataLoader()
        records = loader.load_csv(str(csv_file))
        print(f"加载了 {len(records)} 条原始记录")

        preprocessor = DataPreprocessor()
        processed = preprocessor.preprocess(records)
        print(f"预处理后 {len(processed)} 条记录")

        # 检测异常
        anomalies = preprocessor.detect_anomalies(processed)
        print(f"检测到 {len(anomalies)} 条异常记录")

        # 统计分布
        diag_dist = preprocessor.compute_field_distribution(processed, "diagnosis_codes")
        print(f"诊断编码种类: {len(diag_dist)}")

        dept_dist = preprocessor.compute_field_distribution(processed, "department")
        print(f"科室分布: {dept_dist}")
    else:
        print(f"示例数据文件不存在: {csv_file}")