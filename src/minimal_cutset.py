"""
医保风控规则反向推断 - 最小拒付条件组合识别（最小割集）
实现布尔逻辑最小化，识别导致拒付的最小字段组合
区分「核心规则」（必然拒付）和「边缘规则」（与其他条件组合才拒付）
"""

from typing import List, Dict, Set, Tuple, Optional, Any, FrozenSet
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import json
import itertools

from .data_models import ClaimRecord, DenialFlag, MinimalCutSet, RiskLevel


class MinimalCutsetFinder:
    """最小割集查找器"""

    def __init__(
        self,
        min_core_coverage: float = 0.9,
        min_edge_coverage: float = 0.3,
    ):
        """
        初始化最小割集查找器

        Args:
            min_core_coverage: 核心规则最小覆盖率（出现在多少比例的拒付案例中）
            min_edge_coverage: 边缘规则最小覆盖率
        """
        self.min_core_coverage = min_core_coverage
        self.min_edge_coverage = min_edge_coverage

        self.denial_records: List[ClaimRecord] = []
        self.normal_records: List[ClaimRecord] = []
        self.all_records: List[ClaimRecord] = []

        # 所有唯一字段条件
        self.all_conditions: Set[str] = set()

        # 布尔矩阵：拒付案例 × 字段条件
        self.boolean_matrix: Dict[str, Set[str]] = {}  # case_id -> conditions

        # 核心规则和边缘规则
        self.core_rules: List[MinimalCutSet] = []
        self.edge_rules: List[MinimalCutSet] = []
        self.all_cutsets: List[MinimalCutSet] = []

        # 覆盖率统计
        self.condition_denial_coverage: Dict[str, float] = {}  # 条件在拒付案例中的覆盖率
        self.condition_normal_coverage: Dict[str, float] = {}  # 条件在正常案例中的覆盖率

    def fit(self, records: List[ClaimRecord]) -> "MinimalCutsetFinder":
        """
        从结算记录中识别最小割集

        Args:
            records: 结算记录列表

        Returns:
            self
        """
        self.all_records = records

        # 分离拒付和正常案例
        self.denial_records = [
            r for r in records if r.denial_flag == DenialFlag.DENIED
        ]
        self.normal_records = [
            r for r in records if r.denial_flag == DenialFlag.NORMAL
        ]

        # 构建布尔矩阵
        self._build_boolean_matrix()

        # 计算条件覆盖率
        self._compute_condition_coverage()

        # 识别核心规则和边缘规则
        self._identify_core_rules()
        self._identify_edge_rules()

        # 合并所有割集
        self._merge_cutsets()

        return self

    def _record_to_transaction(self, record: ClaimRecord) -> Set[str]:
        """
        将单条记录转换为字段条件集合

        Returns:
            字段条件集合
        """
        transaction = set()

        # 添加诊断编码（前缀 DIA_）
        for code in record.diagnosis_codes:
            transaction.add(f"DIA_{code}")

        # 添加手术编码（前缀 SUR_）
        for code in record.surgery_codes:
            transaction.add(f"SUR_{code}")

        # 添加计费项目（前缀 BIL_）
        for item in record.billing_items:
            transaction.add(f"BIL_{item}")

        # 添加科室（前缀 DEPT_）
        if record.department:
            transaction.add(f"DEPT_{record.department}")

        # 添加医保类型（前缀 INS_）
        if record.insurance_type:
            transaction.add(f"INS_{record.insurance_type}")

        return transaction

    def _build_boolean_matrix(self) -> None:
        """构建布尔矩阵（拒付案例 × 字段条件）"""
        self.boolean_matrix = {}
        self.all_conditions = set()

        for record in self.denial_records:
            conditions = self._record_to_transaction(record)
            self.boolean_matrix[record.case_id] = conditions
            self.all_conditions.update(conditions)

        # 同时记录正常案例的条件（用于区分核心和边缘）
        for record in self.normal_records:
            conditions = self._record_to_transaction(record)
            self.all_conditions.update(conditions)

    def _compute_condition_coverage(self) -> None:
        """计算每个条件在拒付和正常案例中的覆盖率"""
        n_denial = len(self.denial_records) if self.denial_records else 1
        n_normal = len(self.normal_records) if self.normal_records else 1

        # 统计每个条件在拒付案例中出现次数
        denial_condition_counts: Counter = Counter()
        for conditions in self.boolean_matrix.values():
            denial_condition_counts.update(conditions)

        # 统计每个条件在正常案例中出现次数
        normal_condition_counts: Counter = Counter()
        for record in self.normal_records:
            conditions = self._record_to_transaction(record)
            normal_condition_counts.update(conditions)

        # 计算覆盖率
        for condition in self.all_conditions:
            denial_count = denial_condition_counts.get(condition, 0)
            normal_count = normal_condition_counts.get(condition, 0)

            self.condition_denial_coverage[condition] = denial_count / n_denial
            self.condition_normal_coverage[condition] = normal_count / n_normal

    def _identify_core_rules(self) -> None:
        """
        识别核心规则

        核心规则定义：
        1. 在>=min_core_coverage比例的拒付案例中出现
        2. 在正常案例中的覆盖率明显低于拒付案例
        """
        self.core_rules = []

        for condition in self.all_conditions:
            denial_cov = self.condition_denial_coverage.get(condition, 0)
            normal_cov = self.condition_normal_coverage.get(condition, 0)

            # 核心条件：在拒付案例中高覆盖率，且与正常案例有明显差异
            if denial_cov >= self.min_core_coverage and denial_cov > normal_cov:
                cutset = MinimalCutSet(
                    cutset_id=f"CORE_{condition}",
                    conditions=[condition],
                    is_core=True,
                    coverage=denial_cov,
                    description=self._condition_to_description(condition, denial_cov, True),
                )
                self.core_rules.append(cutset)

        # 按覆盖率排序
        self.core_rules.sort(key=lambda x: x.coverage, reverse=True)

    def _identify_edge_rules(self) -> None:
        """
        识别边缘规则

        边缘规则定义：
        1. 在拒付案例中的覆盖率 < min_core_coverage
        2. 但与其他条件组合时会导致拒付
        """
        self.edge_rules = []

        # 找出核心条件集合
        core_conditions = set()
        for rule in self.core_rules:
            if rule.conditions:
                core_conditions.update(rule.conditions)

        # 分析非核心条件
        non_core_conditions = self.all_conditions - core_conditions

        # 检查每个非核心条件是否与核心条件组合会导致拒付
        for non_core_cond in non_core_conditions:
            denial_cov = self.condition_denial_coverage.get(non_core_cond, 0)
            normal_cov = self.condition_normal_coverage.get(non_core_cond, 0)

            if denial_cov >= self.min_edge_coverage and denial_cov > normal_cov:
                cutset = MinimalCutSet(
                    cutset_id=f"EDGE_{non_core_cond}",
                    conditions=[non_core_cond],
                    is_core=False,
                    coverage=denial_cov,
                    description=self._condition_to_description(non_core_cond, denial_cov, False),
                )
                self.edge_rules.append(cutset)

        # 检查条件组合（边缘组合规则）
        self._identify_combination_edge_rules(core_conditions, non_core_conditions)

        # 按覆盖率排序
        self.edge_rules.sort(key=lambda x: x.coverage, reverse=True)

    def _identify_combination_edge_rules(
        self,
        core_conditions: Set[str],
        non_core_conditions: Set[str],
    ) -> None:
        """
        识别组合边缘规则

        某些条件本身不导致拒付，但与核心条件组合时会触发拒付
        """
        # 构建拒付案例的条件集合
        denial_condition_sets: List[Set[str]] = list(self.boolean_matrix.values())

        # 检查非核心条件与核心条件的组合
        for non_core_cond in non_core_conditions:
            # 找出包含该非核心条件的所有拒付案例
            cases_with_cond = [
                case_id for case_id, conds in self.boolean_matrix.items()
                if non_core_cond in conds
            ]

            if not cases_with_cond:
                continue

            n_cases_with_cond = len(cases_with_cond)

            # 检查该非核心条件与每个核心条件的组合
            for core_cond in core_conditions:
                # 找出同时包含该非核心条件和该核心条件的拒付案例
                cases_with_both = [
                    case_id for case_id in cases_with_cond
                    if core_cond in self.boolean_matrix.get(case_id, set())
                ]

                n_cases_with_both = len(cases_with_both)

                if n_cases_with_both > 0:
                    # 计算组合的覆盖率
                    combined_coverage = n_cases_with_both / len(self.denial_records)

                    # 检查该组合是否仅出现在拒付案例中（区分度高）
                    normal_with_both = 0
                    for record in self.normal_records:
                        record_conds = self._record_to_transaction(record)
                        if core_cond in record_conds and non_core_cond in record_conds:
                            normal_with_both += 1

                    if normal_with_both == 0 and combined_coverage >= self.min_edge_coverage:
                        # 发现一个有效的组合边缘规则
                        existing = False
                        for rule in self.edge_rules:
                            if set(rule.conditions) == {core_cond, non_core_cond}:
                                existing = True
                                break

                        if not existing:
                            cutset = MinimalCutSet(
                                cutset_id=f"EDGE_{core_cond}+{non_core_cond}",
                                conditions=[core_cond, non_core_cond],
                                is_core=False,
                                coverage=combined_coverage,
                                description=(
                                    f"组合条件（核心+边缘）：{self._condition_prefix_to_name(core_cond)} + "
                                    f"{self._condition_prefix_to_name(non_core_cond)}，"
                                    f"在{combined_coverage:.1%}的拒付案例中出现"
                                ),
                            )
                            self.edge_rules.append(cutset)

    def _condition_to_description(self, condition: str, coverage: float, is_core: bool) -> str:
        """将条件转换为可读描述"""
        rule_type = "核心规则" if is_core else "边缘规则"
        name = self._condition_prefix_to_name(condition)
        return f"{rule_type}：{name}，在{coverage:.1%}的拒付案例中出现"

    def _condition_prefix_to_name(self, condition: str) -> str:
        """将带前缀的条件转换为可读名称"""
        if condition.startswith("DIA_"):
            return f"诊断编码{condition[4:]}"
        elif condition.startswith("SUR_"):
            return f"手术编码{condition[4:]}"
        elif condition.startswith("BIL_"):
            return f"计费项目{condition[4:]}"
        elif condition.startswith("DEPT_"):
            return f"科室{condition[5:]}"
        elif condition.startswith("INS_"):
            return f"医保类型{condition[4:]}"
        else:
            return condition

    def _merge_cutsets(self) -> None:
        """合并所有割集并按覆盖率排序"""
        self.all_cutsets = self.core_rules + self.edge_rules
        self.all_cutsets.sort(key=lambda x: (not x.is_core, -x.coverage))

    def get_core_rules(self, top_n: int = 20) -> List[MinimalCutSet]:
        """
        获取核心规则

        Args:
            top_n: 返回前N条

        Returns:
            核心规则列表
        """
        return self.core_rules[:top_n]

    def get_edge_rules(self, top_n: int = 20) -> List[MinimalCutSet]:
        """
        获取边缘规则

        Args:
            top_n: 返回前N条

        Returns:
            边缘规则列表
        """
        return self.edge_rules[:top_n]

    def get_all_cutsets(self, top_n: int = 50) -> List[MinimalCutSet]:
        """
        获取所有割集

        Args:
            top_n: 返回前N条

        Returns:
            所有割集列表
        """
        return self.all_cutsets[:top_n]

    def get_classification_report(self) -> Dict[str, Any]:
        """
        获取规则分类报告

        Returns:
            包含核心规则、边缘规则和统计信息的报告字典
        """
        # 计算每个规则的覆盖案例数
        def count_covered_cases(conditions: List[str]) -> int:
            """计算被给定条件覆盖的拒付案例数"""
            count = 0
            for case_conds in self.boolean_matrix.values():
                if all(c in case_conds for c in conditions):
                    count += 1
            return count

        core_covered = set()
        for rule in self.core_rules:
            rule.covered_cases = count_covered_cases(rule.conditions)
            core_covered.update(
                case_id for case_id, case_conds in self.boolean_matrix.items()
                if all(c in case_conds for c in rule.conditions)
            )

        edge_covered = set()
        for rule in self.edge_rules:
            rule.covered_cases = count_covered_cases(rule.conditions)
            edge_covered.update(
                case_id for case_id, case_conds in self.boolean_matrix.items()
                if all(c in case_conds for c in rule.conditions)
            )

        # 只被边缘规则覆盖的案例（核心规则未覆盖）
        edge_only_covered = edge_covered - core_covered

        # 计算提升度（与基础拒付率对比）
        base_denial_rate = len(self.denial_records) / len(self.all_records) if self.all_records else 0

        for rule in self.all_cutsets:
            if rule.conditions:
                # 计算该条件组合在所有案例中的出现率
                cond_appearance = sum(
                    1 for record in self.all_records
                    if all(c in self._record_to_transaction(record) for c in rule.conditions)
                )
                all_appearance_rate = cond_appearance / len(self.all_records) if self.all_records else 0

                if all_appearance_rate > 0:
                    rule.lift = rule.coverage / all_appearance_rate
                else:
                    rule.lift = 0

        return {
            "summary": {
                "total_denial_records": len(self.denial_records),
                "total_normal_records": len(self.normal_records),
                "total_all_records": len(self.all_records),
                "base_denial_rate": round(base_denial_rate, 4),
                "total_core_rules": len(self.core_rules),
                "total_edge_rules": len(self.edge_rules),
                "core_rules_covered_cases": len(core_covered),
                "edge_rules_covered_cases": len(edge_covered),
                "edge_only_covered_cases": len(edge_only_covered),
                "core_coverage_rate": len(core_covered) / len(self.denial_records) if self.denial_records else 0,
                "edge_coverage_rate": len(edge_covered) / len(self.denial_records) if self.denial_records else 0,
            },
            "core_rules": [rule.to_dict() for rule in self.core_rules],
            "edge_rules": [rule.to_dict() for rule in self.edge_rules],
            "all_rules": [rule.to_dict() for rule in self.all_cutsets],
        }

    def export_classification_json(self, filepath: str) -> None:
        """
        导出规则分类报告为JSON文件

        Args:
            filepath: 输出文件路径
        """
        report = self.get_classification_report()

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

    def get_summary(self) -> Dict[str, Any]:
        """
        获取最小割集查找摘要

        Returns:
            摘要信息字典
        """
        base_denial_rate = len(self.denial_records) / len(self.all_records) if self.all_records else 0

        core_covered = sum(
            1 for case_conds in self.boolean_matrix.values()
            if any(all(c in case_conds for c in rule.conditions) for rule in self.core_rules)
        )

        return {
            "total_core_rules": len(self.core_rules),
            "total_edge_rules": len(self.edge_rules),
            "total_cutsets": len(self.all_cutsets),
            "core_rules_coverage_rate": core_covered / len(self.denial_records) if self.denial_records else 0,
            "base_denial_rate": round(base_denial_rate, 4),
            "analyzed_conditions": len(self.all_conditions),
            "denial_cases_analyzed": len(self.boolean_matrix),
        }


def find_minimal_cutsets(
    records: List[ClaimRecord],
    min_core_coverage: float = 0.9,
    min_edge_coverage: float = 0.3,
    top_n: int = 50,
) -> Tuple[List[MinimalCutSet], Dict[str, Any]]:
    """
    便捷函数：查找最小割集

    Args:
        records: 结算记录列表
        min_core_coverage: 核心规则最小覆盖率
        min_edge_coverage: 边缘规则最小覆盖率
        top_n: 返回前N条规则

    Returns:
        (MinimalCutSet列表, 报告字典)
    """
    finder = MinimalCutsetFinder(
        min_core_coverage=min_core_coverage,
        min_edge_coverage=min_edge_coverage,
    )
    finder.fit(records)

    cutsets = finder.get_all_cutsets(top_n=top_n)
    report = finder.get_classification_report()

    return cutsets, report


if __name__ == "__main__":
    # 测试代码
    from data_loader import DataLoader
    from preprocessor import DataPreprocessor
    from pathlib import Path

    data_dir = Path(__file__).parent.parent / "data"
    csv_file = data_dir / "sample_claims.csv"

    if csv_file.exists():
        loader = DataLoader()
        records = loader.load_csv(str(csv_file))
        print(f"加载了 {len(records)} 条原始记录")

        # 预处理
        preprocessor = DataPreprocessor()
        processed = preprocessor.preprocess(records)
        print(f"预处理后 {len(processed)} 条记录")

        # 查找最小割集
        finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        finder.fit(processed)

        print(f"\n=== 最小割集摘要 ===")
        summary = finder.get_summary()
        for key, value in summary.items():
            print(f"  {key}: {value}")

        print(f"\n=== 核心规则（前5条）===")
        core_rules = finder.get_core_rules(top_n=5)
        for rule in core_rules:
            print(f"  {rule.cutset_id}: {rule.description}")

        print(f"\n=== 边缘规则（前5条）===")
        edge_rules = finder.get_edge_rules(top_n=5)
        for rule in edge_rules:
            print(f"  {rule.cutset_id}: {rule.description}")

        print(f"\n=== 规则分类报告 ===")
        report = finder.get_classification_report()
        print(f"核心规则覆盖案例数: {report['summary']['core_rules_covered_cases']}")
        print(f"边缘规则覆盖案例数: {report['summary']['edge_rules_covered_cases']}")
        print(f"仅边缘规则覆盖案例数: {report['summary']['edge_only_covered_cases']}")
    else:
        print(f"示例数据文件不存在: {csv_file}")