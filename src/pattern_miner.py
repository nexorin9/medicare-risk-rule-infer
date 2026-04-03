"""
医保风控规则反向推断 - 拒付模式挖掘引擎
实现频繁项集挖掘和关联规则挖掘（Apriori算法）
"""

from typing import List, Dict, Set, Tuple, Optional, Any
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import json

from .data_models import ClaimRecord, DenialFlag, MiningRule, RiskLevel


@dataclass
class FrequentItemset:
    """频繁项集"""
    items: Set[str] = field(default_factory=set)
    support: float = 0.0
    denial_count: int = 0
    total_count: int = 0

    def __hash__(self):
        return hash(frozenset(self.items))

    def __eq__(self, other):
        return frozenset(self.items) == frozenset(other.items)


@dataclass
class AssociationRule:
    """关联规则"""
    antecedent: Set[str] = field(default_factory=set)
    consequent: str = ""
    support: float = 0.0  # P(antecedent ∪ consequent)
    confidence: float = 0.0  # P(consequent | antecedent)
    lift: float = 0.0  # lift = confidence / P(consequent)
    confidence_diff: float = 0.0  # confidence - P(consequent)
    denial_count: int = 0
    total_count: int = 0

    def to_rule_id(self) -> str:
        """生成规则ID"""
        items_str = "_".join(sorted(self.antecedent))
        return f"R_{items_str}__{self.consequent}"


class PatternMiner:
    """拒付模式挖掘器"""

    def __init__(
        self,
        min_support: float = 0.05,
        min_confidence: float = 0.5,
        max_itemset_size: int = 4,
    ):
        """
        初始化挖掘器

        Args:
            min_support: 最小支持度阈值（项集在所有案例中出现的比例）
            min_confidence: 最小置信度阈值（规则可靠性的最低要求）
            max_itemset_size: 最大项集大小（避免组合爆炸）
        """
        self.min_support = min_support
        self.min_confidence = min_confidence
        self.max_itemset_size = max_itemset_size

        self.frequent_itemsets: List[FrequentItemset] = []
        self.association_rules: List[AssociationRule] = []
        self.all_transactions: List[Set[str]] = []
        self.denial_transactions: List[Set[str]] = []
        self.total_records: int = 0
        self.denial_records: int = 0
        self.denial_rate: float = 0.0

        # 字段值到编码的映射（用于生成可读规则描述）
        self.field_prefixes: Dict[str, str] = {
            "DIA_": "诊断",
            "SUR_": "手术",
            "BIL_": "计费项目",
            "DEPT_": "科室",
            "INS_": "医保类型",
        }

    def fit(self, records: List[ClaimRecord]) -> "PatternMiner":
        """
        从结算记录中挖掘频繁项集和关联规则

        Args:
            records: 结算记录列表

        Returns:
            self
        """
        self.total_records = len(records)
        self.denial_records = sum(
            1 for r in records if r.denial_flag == DenialFlag.DENIED
        )
        self.denial_rate = (
            self.denial_records / self.total_records if self.total_records > 0 else 0
        )

        # 将记录转换为事务
        self._records_to_transactions(records)

        # Step 1: 频繁项集挖掘
        self.frequent_itemsets = self._apriori()

        # Step 2: 关联规则挖掘
        self.association_rules = self._generate_association_rules()

        return self

    def _records_to_transactions(self, records: List[ClaimRecord]) -> None:
        """将结算记录转换为事务集合"""
        self.all_transactions = []
        self.denial_transactions = []

        for record in records:
            transaction = self._record_to_transaction(record)
            self.all_transactions.append(transaction)

            if record.denial_flag == DenialFlag.DENIED:
                self.denial_transactions.append(transaction)

    def _record_to_transaction(self, record: ClaimRecord) -> Set[str]:
        """
        将单条记录转换为事务

        Returns:
            事务集合（包含字段-值对）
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

    def _get_support(self, itemset: Set[str], transactions: List[Set[str]]) -> Tuple[int, float]:
        """
        计算项集的支持度

        Args:
            itemset: 项集
            transactions: 事务列表

        Returns:
            (出现次数, 支持度)
        """
        count = sum(1 for t in transactions if itemset.issubset(t))
        support = count / len(transactions) if transactions else 0
        return count, support

    def _apriori(self) -> List[FrequentItemset]:
        """
        Apriori算法实现

        Returns:
            频繁项集列表
        """
        frequent_itemsets: List[FrequentItemset] = []

        # 获取所有唯一项
        all_items: Set[str] = set()
        for transaction in self.all_transactions:
            all_items.update(transaction)

        # L1: 找到所有频繁1-项集
        current_itemsets = []
        for item in all_items:
            count, support = self._get_support({item}, self.all_transactions)
            if support >= self.min_support:
                # 检查是否与拒付相关
                denial_count, _ = self._get_support({item}, self.denial_transactions)
                itemset = FrequentItemset(
                    items={item},
                    support=support,
                    denial_count=denial_count,
                    total_count=count,
                )
                current_itemsets.append(itemset)
                frequent_itemsets.append(itemset)

        # 迭代生成更大项集
        k = 2
        while current_itemsets and k <= self.max_itemset_size:
            # 生成候选k-项集
            candidates = self._generate_candidates(current_itemsets, k)

            # 剪枝：移除包含非频繁子集的候选
            pruned_candidates = self._prune_candidates(candidates, frequent_itemsets, k - 1)

            # 计算支持度
            next_itemsets = []
            for candidate in pruned_candidates:
                count, support = self._get_support(candidate, self.all_transactions)
                if support >= self.min_support:
                    denial_count, _ = self._get_support(candidate, self.denial_transactions)
                    itemset = FrequentItemset(
                        items=candidate,
                        support=support,
                        denial_count=denial_count,
                        total_count=count,
                    )
                    next_itemsets.append(itemset)
                    frequent_itemsets.append(itemset)

            current_itemsets = next_itemsets
            k += 1

        return frequent_itemsets

    def _generate_candidates(
        self, itemsets: List[FrequentItemset], k: int
    ) -> List[Set[str]]:
        """
        生成候选k-项集

        Args:
            itemsets: 频繁(k-1)-项集列表
            k: 目标项集大小

        Returns:
            候选k-项集列表
        """
        candidates = set()

        # 从频繁项集中提取项集
        itemsets_list = [fi.items for fi in itemsets]

        # 两两合并
        for i in range(len(itemsets_list)):
            for j in range(i + 1, len(itemsets_list)):
                union = itemsets_list[i] | itemsets_list[j]
                if len(union) == k:
                    candidates.add(frozenset(union))

        return [set(c) for c in candidates]

    def _prune_candidates(
        self,
        candidates: List[Set[str]],
        frequent_itemsets: List[FrequentItemset],
        k: int,
    ) -> List[Set[str]]:
        """
        剪枝：移除包含非频繁子集的候选

        Args:
            candidates: 候选项集列表
            frequent_itemsets: 已知频繁项集
            k: 子集大小

        Returns:
            剪枝后的候选列表
        """
        # 构建频繁k-1项集的集合
        frequent_k_minus_1 = set()
        for fi in frequent_itemsets:
            if len(fi.items) == k:
                frequent_k_minus_1.add(frozenset(fi.items))

        pruned = []
        for candidate in candidates:
            # 检查所有k-1子集是否都频繁
            valid = True
            for item in candidate:
                subset = candidate - {item}
                if frozenset(subset) not in frequent_k_minus_1:
                    valid = False
                    break

            if valid:
                pruned.append(candidate)

        return pruned

    def _generate_association_rules(self) -> List[AssociationRule]:
        """
        从频繁项集生成关联规则

        生成规则：antecedent -> denial (consequent = "DENIAL")

        Returns:
            关联规则列表
        """
        rules = []

        # 基础拒付率
        p_denied = self.denial_rate

        for itemset in self.frequent_itemsets:
            if len(itemset.items) < 2:
                continue

            # 生成所有非空真子集作为前件
            items_list = list(itemset.items)
            n = len(items_list)

            for i in range(1, n):
                # 生成所有i元素子集
                from itertools import combinations

                for ante_indices in combinations(range(n), i):
                    antecedent = set(items_list[j] for j in ante_indices)

                    # 计算前件的支持度
                    ante_count, ante_support = self._get_support(
                        antecedent, self.all_transactions
                    )

                    # 计算前件+拒付的支持度（即项集本身）
                    rule_support = itemset.support

                    # 计算置信度 P(拒付 | antecedent)
                    if ante_count > 0:
                        confidence = rule_support / ante_support
                    else:
                        confidence = 0

                    # 计算提升度 lift = confidence / P(denied)
                    if p_denied > 0:
                        lift = confidence / p_denied
                    else:
                        lift = 0

                    # 计算置信差 confidence - P(denied)
                    confidence_diff = confidence - p_denied

                    # 只保留与拒付正相关的规则
                    if confidence >= self.min_confidence and rule_support >= self.min_support:
                        rule = AssociationRule(
                            antecedent=antecedent,
                            consequent="DENIAL",
                            support=rule_support,
                            confidence=confidence,
                            lift=lift,
                            confidence_diff=confidence_diff,
                            denial_count=itemset.denial_count,
                            total_count=itemset.total_count,
                        )
                        rules.append(rule)

        # 按置信度排序
        rules.sort(key=lambda r: r.confidence, reverse=True)

        return rules

    def get_mining_rules(
        self,
        top_n: int = 50,
        min_lift: float = 1.0,
    ) -> List[MiningRule]:
        """
        获取挖掘出的规则（转换为MiningRule格式）

        Args:
            top_n: 返回前N条规则
            min_lift: 最小提升度阈值

        Returns:
            MiningRule列表
        """
        # 过滤提升度阈值
        filtered_rules = [
            r for r in self.association_rules if r.lift >= min_lift
        ]

        # 取前N条
        top_rules = filtered_rules[:top_n]

        mining_rules = []
        for i, rule in enumerate(top_rules):
            # 确定风险等级
            risk_level = self._determine_risk_level(rule)

            # 生成规则描述
            description = self._rule_to_description(rule)

            # 生成整改建议
            suggestion = self._generate_suggestion(rule)

            mining_rule = MiningRule(
                rule_id=rule.to_rule_id(),
                antecedent=sorted(list(rule.antecedent)),
                consequent=rule.consequent,
                support=rule.support,
                confidence=rule.confidence,
                lift=rule.lift,
                risk_level=risk_level,
                description=description,
                suggestion=suggestion,
            )
            mining_rules.append(mining_rule)

        return mining_rules

    def _determine_risk_level(self, rule: AssociationRule) -> RiskLevel:
        """根据置信度和提升度确定风险等级"""
        if rule.confidence >= 0.8 and rule.lift >= 3.0:
            return RiskLevel.HIGH
        elif rule.confidence >= 0.6 and rule.lift >= 2.0:
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.LOW

    def _rule_to_description(self, rule: AssociationRule) -> str:
        """将规则转换为可读描述"""
        conditions = []
        for item in sorted(rule.antecedent):
            # 解析前缀
            if item.startswith("DIA_"):
                conditions.append(f"诊断编码{item[4:]}")
            elif item.startswith("SUR_"):
                conditions.append(f"手术编码{item[4:]}")
            elif item.startswith("BIL_"):
                conditions.append(f"计费项目{item[4:]}")
            elif item.startswith("DEPT_"):
                conditions.append(f"科室{item[5:]}")
            elif item.startswith("INS_"):
                conditions.append(f"医保类型{item[5:]}")

        conditions_str = " + ".join(conditions)
        return (
            f"当{conditions_str}时，拒付置信度{rule.confidence:.1%}，"
            f"提升度{rule.lift:.2f}倍"
        )

    def _generate_suggestion(self, rule: AssociationRule) -> str:
        """生成整改建议"""
        high_risk_items = []
        for item in sorted(rule.antecedent):
            if item.startswith("BIL_"):
                high_risk_items.append(f"计费项目{item[4:]}")
            elif item.startswith("DIA_"):
                high_risk_items.append(f"诊断编码{item[4:]}")

        if high_risk_items:
            return f"建议核查{','.join(high_risk_items)}的计费合理性"
        else:
            return "建议对该类结算组合进行重点审核"

    def get_frequent_itemsets_summary(self) -> Dict[str, Any]:
        """
        获取频繁项集摘要

        Returns:
            摘要信息字典
        """
        by_size = defaultdict(list)
        for itemset in self.frequent_itemsets:
            by_size[len(itemset.items)].append({
                "items": sorted(list(itemset.items)),
                "support": round(itemset.support, 4),
                "denial_rate": round(
                    itemset.denial_count / itemset.total_count
                    if itemset.total_count > 0
                    else 0,
                    4,
                ),
            })

        return {
            "total_frequent_itemsets": len(self.frequent_itemsets),
            "by_size": {k: len(v) for k, v in by_size.items()},
            "total_association_rules": len(self.association_rules),
            "min_support": self.min_support,
            "min_confidence": self.min_confidence,
        }

    def export_rules_json(self, filepath: str, top_n: int = 50) -> None:
        """
        导出规则为JSON文件

        Args:
            filepath: 输出文件路径
            top_n: 导出前N条规则
        """
        rules = self.get_mining_rules(top_n=top_n)
        rules_data = [rule.to_dict() for rule in rules]

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "rules": rules_data,
                    "summary": self.get_frequent_itemsets_summary(),
                },
                f,
                ensure_ascii=False,
                indent=2,
            )

    def get_high_risk_itemsets(self, min_denial_rate: float = 0.5) -> List[FrequentItemset]:
        """
        获取高拒付率的频繁项集

        Args:
            min_denial_rate: 最小拒付率

        Returns:
            高风险频繁项集列表
        """
        high_risk = []
        for itemset in self.frequent_itemsets:
            if itemset.total_count > 0:
                denial_rate = itemset.denial_count / itemset.total_count
                if denial_rate >= min_denial_rate and len(itemset.items) >= 1:
                    high_risk.append(itemset)

        high_risk.sort(key=lambda x: x.denial_count / x.total_count if x.total_count > 0 else 0, reverse=True)
        return high_risk


def mine_patterns(
    records: List[ClaimRecord],
    min_support: float = 0.05,
    min_confidence: float = 0.5,
    top_n: int = 50,
) -> Tuple[List[MiningRule], List[FrequentItemset]]:
    """
    便捷函数：挖掘拒付模式

    Args:
        records: 结算记录列表
        min_support: 最小支持度
        min_confidence: 最小置信度
        top_n: 返回前N条规则

    Returns:
        (MiningRule列表, FrequentItemset列表)
    """
    miner = PatternMiner(min_support=min_support, min_confidence=min_confidence)
    miner.fit(records)

    rules = miner.get_mining_rules(top_n=top_n)
    itemsets = miner.frequent_itemsets

    return rules, itemsets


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

        # 挖掘模式
        miner = PatternMiner(min_support=0.05, min_confidence=0.5)
        miner.fit(processed)
        print(f"发现 {len(miner.frequent_itemsets)} 个频繁项集")
        print(f"生成 {len(miner.association_rules)} 条关联规则")

        # 输出摘要
        summary = miner.get_frequent_itemsets_summary()
        print(f"频繁项集摘要: {summary}")

        # 输出前10条规则
        rules = miner.get_mining_rules(top_n=10)
        print("\n前10条规则:")
        for rule in rules:
            print(f"  {rule.rule_id}: {rule.description}")
            print(f"    风险等级: {rule.risk_level.value}, 建议: {rule.suggestion}")
    else:
        print(f"示例数据文件不存在: {csv_file}")