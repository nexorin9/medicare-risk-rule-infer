"""
医保风控规则反向推断 - 因果规则推断模块
基于拒付案例与正常案例的对比，计算因果贡献度，识别必要条件和充分条件
"""

from typing import List, Dict, Set, Tuple, Optional, Any
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import json

from .data_models import ClaimRecord, DenialFlag, CausalRule, RiskLevel


class CausalInferrer:
    """因果规则推断器"""

    def __init__(
        self,
        min_necessary_score: float = 0.5,
        min_sufficient_score: float = 0.3,
    ):
        """
        初始化因果推断器

        Args:
            min_necessary_score: 必要条件最小因果贡献度阈值
            min_sufficient_score: 充分条件最小因果贡献度阈值
        """
        self.min_necessary_score = min_necessary_score
        self.min_sufficient_score = min_sufficient_score

        self.denial_records: List[ClaimRecord] = []
        self.normal_records: List[ClaimRecord] = []
        self.all_records: List[ClaimRecord] = []

        # 字段值到出现次数的映射
        self.denial_field_counts: Counter = Counter()  # 在拒付案例中的出现次数
        self.normal_field_counts: Counter = Counter()  # 在正常案例中的出现次数
        self.all_field_counts: Counter = Counter()  # 在所有案例中的出现次数

        # 必要条件和充分条件
        self.necessary_conditions: List[CausalRule] = []
        self.sufficient_conditions: List[CausalRule] = []
        self.all_causal_rules: List[CausalRule] = []

        # 基础拒付率
        self.base_denial_rate: float = 0.0

    def fit(self, records: List[ClaimRecord]) -> "CausalInferrer":
        """
        从结算记录中推断因果规则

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

        # 计算基础拒付率
        self.base_denial_rate = (
            len(self.denial_records) / len(records) if records else 0
        )

        # 统计字段值出现次数
        self._count_field_occurrences()

        # 计算因果贡献度
        self._compute_causal_scores()

        # 识别必要条件和充分条件
        self._identify_necessary_conditions()
        self._identify_sufficient_conditions()

        # 合并并排序所有因果规则
        self._merge_and_sort_rules()

        return self

    def _record_to_transaction(self, record: ClaimRecord) -> Set[str]:
        """
        将单条记录转换为字段集合

        Returns:
            字段集合（包含字段-值对）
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

    def _count_field_occurrences(self) -> None:
        """统计各字段值在拒付组和正常组中的出现次数"""
        self.denial_field_counts = Counter()
        self.normal_field_counts = Counter()
        self.all_field_counts = Counter()

        # 统计拒付组
        for record in self.denial_records:
            transaction = self._record_to_transaction(record)
            self.denial_field_counts.update(transaction)

        # 统计正常组
        for record in self.normal_records:
            transaction = self._record_to_transaction(record)
            self.normal_field_counts.update(transaction)

        # 统计所有记录
        for record in self.all_records:
            transaction = self._record_to_transaction(record)
            self.all_field_counts.update(transaction)

    def _compute_causal_scores(self) -> None:
        """
        计算每个字段值的因果贡献度

        因果贡献度通过对比拒付组和正常组中该字段值出现的比例差异来衡量
        """
        self.field_causal_scores: Dict[str, Dict[str, float]] = {}

        all_fields = set(self.denial_field_counts.keys()) | set(
            self.normal_field_counts.keys()
        )

        n_denial = len(self.denial_records) if self.denial_records else 1
        n_normal = len(self.normal_records) if self.normal_records else 1
        n_total = len(self.all_records) if self.all_records else 1

        for field_value in all_fields:
            # 在拒付组中的出现率
            denial_rate = self.denial_field_counts.get(field_value, 0) / n_denial

            # 在正常组中的出现率
            normal_rate = self.normal_field_counts.get(field_value, 0) / n_normal

            # 在所有案例中的出现率
            total_rate = self.all_field_counts.get(field_value, 0) / n_total

            # 因果贡献度 = 拒付率差异 * 提升度
            # 如果一个字段只在拒付组出现，正常组不出现，则贡献度最高
            rate_diff = denial_rate - normal_rate

            # 提升度 = 拒付率 / 基础拒付率
            lift = denial_rate / self.base_denial_rate if self.base_denial_rate > 0 else 0

            # 综合因果得分（兼顾差异和提升度）
            causal_score = rate_diff * lift if lift > 1 else rate_diff * 0.5

            self.field_causal_scores[field_value] = {
                "denial_rate": denial_rate,
                "normal_rate": normal_rate,
                "total_rate": total_rate,
                "rate_diff": rate_diff,
                "lift": lift,
                "causal_score": causal_score,
            }

    def _identify_necessary_conditions(self) -> None:
        """
        识别必要拒付条件

        必要条件定义：在所有拒付案例中都出现的条件
        即：P(条件|拒付) ≈ 1
        """
        self.necessary_conditions = []

        n_denial = len(self.denial_records) if self.denial_records else 1

        for field_value, counts in self.denial_field_counts.items():
            # 在拒付案例中的出现率
            presence_rate = counts / n_denial

            # 获取因果得分
            causal_info = self.field_causal_scores.get(field_value, {})
            causal_score = causal_info.get("causal_score", 0.0)

            # 必要条件：出现率 >= 阈值 且 因果得分为正
            if presence_rate >= self.min_necessary_score and causal_score > 0:
                rule = CausalRule(
                    rule_id=f"NEC_{field_value}",
                    condition=field_value,
                    causal_type="necessary",
                    causal_score=causal_score,
                    description=self._field_to_description(field_value, presence_rate, "必要条件"),
                    explanation=f"该条件在{presence_rate:.1%}的拒付案例中出现，是判别拒付的重要依据",
                )
                self.necessary_conditions.append(rule)

        # 按因果得分排序
        self.necessary_conditions.sort(key=lambda r: r.causal_score, reverse=True)

    def _identify_sufficient_conditions(self) -> None:
        """
        识别充分拒付条件

        充分条件定义：单独出现就能导致拒付的条件
        即：P(拒付|条件) >> P(拒付)，提升度很高
        """
        self.sufficient_conditions = []

        for field_value, causal_info in self.field_causal_scores.items():
            lift = causal_info.get("lift", 0)
            denial_rate = causal_info.get("denial_rate", 0)

            # 充分条件：提升度 >= 阈值 且 拒付率高于基础拒付率
            if lift >= 1 + self.min_sufficient_score and denial_rate > self.base_denial_rate:
                rule = CausalRule(
                    rule_id=f"SUF_{field_value}",
                    condition=field_value,
                    causal_type="sufficient",
                    causal_score=causal_info.get("causal_score", 0.0),
                    description=self._field_to_description(field_value, denial_rate, "充分条件"),
                    explanation=f"出现该条件时拒付率为{denial_rate:.1%}，是基础拒付率({self.base_denial_rate:.1%})的{lift:.2f}倍",
                )
                self.sufficient_conditions.append(rule)

        # 按提升度排序
        self.sufficient_conditions.sort(key=lambda r: self.field_causal_scores.get(r.condition, {}).get("lift", 0), reverse=True)

    def _merge_and_sort_rules(self) -> None:
        """合并所有因果规则并按优先级排序"""
        # 合并必要条件和充分条件（去重）
        seen_conditions = set()
        self.all_causal_rules = []

        # 先添加充分条件（通常更重要）
        for rule in self.sufficient_conditions:
            if rule.condition not in seen_conditions:
                seen_conditions.add(rule.condition)
                self.all_causal_rules.append(rule)

        # 再添加必要条件
        for rule in self.necessary_conditions:
            if rule.condition not in seen_conditions:
                seen_conditions.add(rule.condition)
                self.all_causal_rules.append(rule)

        # 按因果得分排序
        self.all_causal_rules.sort(key=lambda r: r.causal_score, reverse=True)

    def _field_to_description(self, field_value: str, rate: float, cond_type: str) -> str:
        """将字段值转换为可读描述"""
        if field_value.startswith("DIA_"):
            return f"{cond_type}：诊断编码{field_value[4:]}（出现率{rate:.1%}）"
        elif field_value.startswith("SUR_"):
            return f"{cond_type}：手术编码{field_value[4:]}（出现率{rate:.1%}）"
        elif field_value.startswith("BIL_"):
            return f"{cond_type}：计费项目{field_value[4:]}（出现率{rate:.1%}）"
        elif field_value.startswith("DEPT_"):
            return f"{cond_type}：科室{field_value[5:]}（出现率{rate:.1%}）"
        elif field_value.startswith("INS_"):
            return f"{cond_type}：医保类型{field_value[4:]}（出现率{rate:.1%}）"
        else:
            return f"{cond_type}：{field_value}（出现率{rate:.1%}）"

    def get_necessary_conditions(self, top_n: int = 20) -> List[CausalRule]:
        """
        获取必要拒付条件

        Args:
            top_n: 返回前N条

        Returns:
            必要条件列表
        """
        return self.necessary_conditions[:top_n]

    def get_sufficient_conditions(self, top_n: int = 20) -> List[CausalRule]:
        """
        获取充分拒付条件

        Args:
            top_n: 返回前N条

        Returns:
            充分条件列表
        """
        return self.sufficient_conditions[:top_n]

    def get_all_causal_rules(self, top_n: int = 50) -> List[CausalRule]:
        """
        获取所有因果规则

        Args:
            top_n: 返回前N条

        Returns:
            因果规则列表
        """
        return self.all_causal_rules[:top_n]

    def get_causal_rules_by_type(self, causal_type: str, top_n: int = 20) -> List[CausalRule]:
        """
        按类型获取因果规则

        Args:
            causal_type: 因果类型（"necessary" 或 "sufficient"）
            top_n: 返回前N条

        Returns:
            符合条件的因果规则列表
        """
        filtered = [r for r in self.all_causal_rules if r.causal_type == causal_type]
        return filtered[:top_n]

    def get_field_causal_analysis(self, field_value: str) -> Optional[Dict[str, Any]]:
        """
        获取特定字段值的详细因果分析

        Args:
            field_value: 字段值

        Returns:
            因果分析详情
        """
        causal_info = self.field_causal_scores.get(field_value)
        if not causal_info:
            return None

        n_denial = len(self.denial_records)
        n_normal = len(self.normal_records)

        return {
            "field_value": field_value,
            "description": self._field_to_description(
                field_value,
                causal_info.get("denial_rate", 0),
                "分析"
            ),
            "denial_count": self.denial_field_counts.get(field_value, 0),
            "normal_count": self.normal_field_counts.get(field_value, 0),
            "total_count": self.all_field_counts.get(field_value, 0),
            "n_denial_records": n_denial,
            "n_normal_records": n_normal,
            "denial_rate": causal_info.get("denial_rate", 0),
            "normal_rate": causal_info.get("normal_rate", 0),
            "rate_diff": causal_info.get("rate_diff", 0),
            "lift": causal_info.get("lift", 0),
            "causal_score": causal_info.get("causal_score", 0),
        }

    def export_causal_rules_json(self, filepath: str, top_n: int = 50) -> None:
        """
        导出因果规则为JSON文件

        Args:
            filepath: 输出文件路径
            top_n: 导出前N条规则
        """
        rules = self.get_all_causal_rules(top_n=top_n)
        rules_data = [rule.to_dict() for rule in rules]

        # 分类统计
        summary = {
            "total_causal_rules": len(self.all_causal_rules),
            "necessary_conditions_count": len(self.necessary_conditions),
            "sufficient_conditions_count": len(self.sufficient_conditions),
            "base_denial_rate": round(self.base_denial_rate, 4),
            "n_denial_records": len(self.denial_records),
            "n_normal_records": len(self.normal_records),
        }

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "causal_rules": rules_data,
                    "summary": summary,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )

    def get_summary(self) -> Dict[str, Any]:
        """
        获取因果推断摘要

        Returns:
            摘要信息字典
        """
        return {
            "total_causal_rules": len(self.all_causal_rules),
            "necessary_conditions_count": len(self.necessary_conditions),
            "sufficient_conditions_count": len(self.sufficient_conditions),
            "base_denial_rate": round(self.base_denial_rate, 4),
            "n_denial_records": len(self.denial_records),
            "n_normal_records": len(self.normal_records),
            "analyzed_fields_count": len(self.field_causal_scores),
        }


def infer_causal_rules(
    records: List[ClaimRecord],
    min_necessary_score: float = 0.5,
    min_sufficient_score: float = 0.3,
    top_n: int = 50,
) -> Tuple[List[CausalRule], Dict[str, Any]]:
    """
    便捷函数：推断因果规则

    Args:
        records: 结算记录列表
        min_necessary_score: 必要条件最小因果贡献度阈值
        min_sufficient_score: 充分条件最小因果贡献度阈值
        top_n: 返回前N条规则

    Returns:
        (CausalRule列表, 摘要字典)
    """
    inferrer = CausalInferrer(
        min_necessary_score=min_necessary_score,
        min_sufficient_score=min_sufficient_score,
    )
    inferrer.fit(records)

    rules = inferrer.get_all_causal_rules(top_n=top_n)
    summary = inferrer.get_summary()

    return rules, summary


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

        # 因果推断
        inferrer = CausalInferrer(min_necessary_score=0.5, min_sufficient_score=0.3)
        inferrer.fit(processed)

        print(f"\n=== 因果推断摘要 ===")
        summary = inferrer.get_summary()
        for key, value in summary.items():
            print(f"  {key}: {value}")

        print(f"\n=== 必要条件（前5条）===")
        necessary = inferrer.get_necessary_conditions(top_n=5)
        for rule in necessary:
            print(f"  {rule.rule_id}: {rule.description}")
            print(f"    因果得分: {rule.causal_score:.4f}, 解释: {rule.explanation}")

        print(f"\n=== 充分条件（前5条）===")
        sufficient = inferrer.get_sufficient_conditions(top_n=5)
        for rule in sufficient:
            causal_info = inferrer.field_causal_scores.get(rule.condition, {})
            print(f"  {rule.rule_id}: {rule.description}")
            print(f"    提升度: {causal_info.get('lift', 0):.2f}, 解释: {rule.explanation}")

        print(f"\n=== 所有因果规则（前10条）===")
        all_rules = inferrer.get_all_causal_rules(top_n=10)
        for rule in all_rules:
            print(f"  [{rule.causal_type}] {rule.condition}: 得分{rule.causal_score:.4f}")
    else:
        print(f"示例数据文件不存在: {csv_file}")