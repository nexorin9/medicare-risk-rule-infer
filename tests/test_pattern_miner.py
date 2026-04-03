"""
PatternMiner单元测试
测试拒付模式挖掘引擎
"""

import pytest
import sys
from pathlib import Path

# 使用已安装的包导入
from src.pattern_miner import PatternMiner, FrequentItemset, AssociationRule, mine_patterns
from src.data_models import ClaimRecord, DenialFlag, RiskLevel


def create_mock_record(
    case_id: str,
    diagnosis_codes: list,
    surgery_codes: list,
    billing_items: list,
    department: str = "内科",
    insurance_type: str = "城镇职工",
    denial_flag: DenialFlag = DenialFlag.NORMAL,
) -> ClaimRecord:
    """创建模拟结算记录"""
    return ClaimRecord(
        case_id=case_id,
        diagnosis_codes=diagnosis_codes,
        surgery_codes=surgery_codes,
        billing_items=billing_items,
        total_amount=1000.0,
        item_count=len(billing_items),
        denial_flag=denial_flag,
        department=department,
        insurance_type=insurance_type,
    )


class TestPatternMiner:
    """PatternMiner测试类"""

    def test_initialization(self):
        """测试初始化参数"""
        miner = PatternMiner(min_support=0.1, min_confidence=0.6, max_itemset_size=3)
        assert miner.min_support == 0.1
        assert miner.min_confidence == 0.6
        assert miner.max_itemset_size == 3
        assert miner.frequent_itemsets == []
        assert miner.association_rules == []

    def test_record_to_transaction(self):
        """测试记录转换为事务"""
        miner = PatternMiner()
        record = create_mock_record(
            case_id="TEST001",
            diagnosis_codes=["J18.9"],
            surgery_codes=["S1"],
            billing_items=["B001", "B002"],
            department="内科",
            insurance_type="城镇职工",
        )

        transaction = miner._record_to_transaction(record)

        assert "DIA_J18.9" in transaction
        assert "SUR_S1" in transaction
        assert "BIL_B001" in transaction
        assert "BIL_B002" in transaction
        assert "DEPT_内科" in transaction
        assert "INS_城镇职工" in transaction

    def test_support_calculation(self):
        """测试支持度计算"""
        miner = PatternMiner()
        transactions = [
            {"A", "B", "C"},
            {"A", "B"},
            {"A", "C"},
            {"B", "C"},
            {"A"},
        ]

        # 测试单个项
        count, support = miner._get_support({"A"}, transactions)
        assert count == 4
        assert support == 0.8

        # 测试项集
        count, support = miner._get_support({"A", "B"}, transactions)
        assert count == 2
        assert support == 0.4

        # 测试不存在的项集
        count, support = miner._get_support({"A", "D"}, transactions)
        assert count == 0
        assert support == 0.0

    def test_fit_with_empty_records(self):
        """测试空记录列表"""
        miner = PatternMiner()
        miner.fit([])

        assert miner.total_records == 0
        assert miner.denial_records == 0
        assert miner.denial_rate == 0.0

    def test_fit_with_all_normal(self):
        """测试全部正常记录"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        miner = PatternMiner(min_support=0.1, min_confidence=0.5)
        miner.fit(records)

        assert miner.total_records == 3
        assert miner.denial_records == 0
        assert miner.denial_rate == 0.0

    def test_fit_with_all_denied(self):
        """测试全部拒付记录"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
        ]

        miner = PatternMiner(min_support=0.1, min_confidence=0.5)
        miner.fit(records)

        assert miner.total_records == 3
        assert miner.denial_records == 3
        assert miner.denial_rate == 1.0

    def test_fit_mixed_records(self):
        """测试混合记录"""
        records = [
            create_mock_record("TEST001", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST002", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST004", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST005", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST006", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST007", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST008", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST009", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST010", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
        ]

        miner = PatternMiner(min_support=0.3, min_confidence=0.5)
        miner.fit(records)

        assert miner.total_records == 10
        assert miner.denial_records == 5
        assert miner.denial_rate == 0.5

    def test_apriori_frequent_itemsets(self):
        """测试Apriori算法频繁项集挖掘"""
        records = [
            create_mock_record("TEST001", ["J18.9"], ["S1"], ["B001", "B002"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], ["S1"], ["B001", "B002"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], ["S1"], ["B001", "B002"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], ["S1"], ["B001", "B002"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST005", ["J18.9"], ["S1"], ["B001", "B002"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST006", ["J18.9"], ["S1"], ["B001", "B002"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST007", ["J18.9"], ["S1"], ["B001", "B002"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST008", ["J18.9"], ["S1"], ["B001", "B002"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST009", ["J18.9"], ["S1"], ["B001", "B002"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST010", ["J18.9"], ["S1"], ["B001", "B002"], denial_flag=DenialFlag.NORMAL),
        ]

        miner = PatternMiner(min_support=0.4, min_confidence=0.5)
        miner.fit(records)

        # 验证频繁项集
        assert len(miner.frequent_itemsets) > 0

        # 验证频繁项集结构
        for itemset in miner.frequent_itemsets:
            assert isinstance(itemset, FrequentItemset)
            assert len(itemset.items) > 0
            assert itemset.support >= 0.4

    def test_association_rules_generation(self):
        """测试关联规则生成"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST005", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST006", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST007", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST008", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST009", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST010", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        miner = PatternMiner(min_support=0.4, min_confidence=0.5)
        miner.fit(records)

        # 验证关联规则
        for rule in miner.association_rules:
            assert isinstance(rule, AssociationRule)
            assert "DENIAL" == rule.consequent
            assert len(rule.antecedent) > 0
            assert rule.confidence >= 0.5

    def test_get_mining_rules(self):
        """测试获取挖掘规则"""
        records = [
            create_mock_record("TEST001", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST005", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST006", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST007", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST008", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST009", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST010", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        miner = PatternMiner(min_support=0.4, min_confidence=0.5)
        miner.fit(records)

        rules = miner.get_mining_rules(top_n=10)

        for rule in rules:
            assert rule.rule_id.startswith("R_")
            assert rule.consequent == "DENIAL"
            assert len(rule.antecedent) > 0
            assert isinstance(rule.risk_level, RiskLevel)
            assert rule.support > 0
            assert rule.confidence > 0
            assert rule.lift > 0

    def test_get_frequent_itemsets_summary(self):
        """测试频繁项集摘要"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST005", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        miner = PatternMiner(min_support=0.2, min_confidence=0.5)
        miner.fit(records)

        summary = miner.get_frequent_itemsets_summary()

        assert "total_frequent_itemsets" in summary
        assert "by_size" in summary
        assert "total_association_rules" in summary
        assert "min_support" in summary
        assert "min_confidence" in summary

    def test_get_high_risk_itemsets(self):
        """测试高风险频繁项集"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST005", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST006", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST007", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST008", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST009", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST010", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        miner = PatternMiner(min_support=0.4, min_confidence=0.5)
        miner.fit(records)

        high_risk = miner.get_high_risk_itemsets(min_denial_rate=0.5)

        for itemset in high_risk:
            if itemset.total_count > 0:
                denial_rate = itemset.denial_count / itemset.total_count
                assert denial_rate >= 0.5

    def test_mine_patterns_convenience_function(self):
        """测试便捷函数mine_patterns"""
        records = [
            create_mock_record("TEST001", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST005", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST006", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST007", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST008", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST009", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST010", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        rules, itemsets = mine_patterns(records, min_support=0.4, min_confidence=0.5)

        assert isinstance(rules, list)
        assert isinstance(itemsets, list)

    def test_rule_to_description(self):
        """测试规则描述生成"""
        miner = PatternMiner()

        # 测试各种前缀
        rule = AssociationRule(
            antecedent={"DIA_J18.9", "BIL_B001", "SUR_S1"},
            consequent="DENIAL",
            support=0.5,
            confidence=0.8,
            lift=2.5,
        )

        desc = miner._rule_to_description(rule)
        assert "诊断编码J18.9" in desc
        assert "计费项目B001" in desc
        assert "手术编码S1" in desc
        assert "拒付置信度" in desc
        assert "提升度" in desc

    def test_determine_risk_level(self):
        """测试风险等级判定"""
        miner = PatternMiner()

        # 高风险
        high_rule = AssociationRule(
            antecedent={"DIA_J18.9"},
            consequent="DENIAL",
            support=0.5,
            confidence=0.85,
            lift=3.5,
        )
        assert miner._determine_risk_level(high_rule) == RiskLevel.HIGH

        # 中风险
        medium_rule = AssociationRule(
            antecedent={"DIA_J18.9"},
            consequent="DENIAL",
            support=0.5,
            confidence=0.65,
            lift=2.5,
        )
        assert miner._determine_risk_level(medium_rule) == RiskLevel.MEDIUM

        # 低风险
        low_rule = AssociationRule(
            antecedent={"DIA_J18.9"},
            consequent="DENIAL",
            support=0.5,
            confidence=0.5,
            lift=1.5,
        )
        assert miner._determine_risk_level(low_rule) == RiskLevel.LOW


class TestFrequentItemset:
    """FrequentItemset数据类测试"""

    def test_hash_and_equality(self):
        """测试哈希和相等性"""
        itemset1 = FrequentItemset(items={"A", "B"}, support=0.5)
        itemset2 = FrequentItemset(items={"B", "A"}, support=0.6)
        itemset3 = FrequentItemset(items={"A", "C"}, support=0.5)

        # 相同项集应该哈希相同
        assert hash(itemset1) == hash(itemset2)

        # 不同项集应该哈希不同
        assert hash(itemset1) != hash(itemset3)


class TestAssociationRule:
    """AssociationRule数据类测试"""

    def test_to_rule_id(self):
        """测试规则ID生成"""
        rule = AssociationRule(
            antecedent={"BIL_B001", "DIA_J18.9"},
            consequent="DENIAL",
            support=0.5,
            confidence=0.8,
            lift=2.0,
        )

        rule_id = rule.to_rule_id()
        assert rule_id.startswith("R_")
        assert "DENIAL" in rule_id
        assert "BIL_B001" in rule_id or "DIA_J18.9" in rule_id


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
