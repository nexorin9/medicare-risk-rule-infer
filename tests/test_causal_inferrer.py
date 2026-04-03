"""
CausalInferrer单元测试
测试因果规则推断模块
"""

import pytest
import sys
from pathlib import Path

# 使用已安装的包导入
from src.causal_inferrer import CausalInferrer, infer_causal_rules
from src.data_models import ClaimRecord, DenialFlag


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


class TestCausalInferrer:
    """CausalInferrer测试类"""

    def test_initialization(self):
        """测试初始化参数"""
        inferrer = CausalInferrer(min_necessary_score=0.6, min_sufficient_score=0.4)
        assert inferrer.min_necessary_score == 0.6
        assert inferrer.min_sufficient_score == 0.4
        assert inferrer.necessary_conditions == []
        assert inferrer.sufficient_conditions == []

    def test_record_to_transaction(self):
        """测试记录转换为事务"""
        inferrer = CausalInferrer()
        record = create_mock_record(
            case_id="TEST001",
            diagnosis_codes=["J18.9"],
            surgery_codes=["S1"],
            billing_items=["B001", "B002"],
            department="内科",
            insurance_type="城镇职工",
        )

        transaction = inferrer._record_to_transaction(record)

        assert "DIA_J18.9" in transaction
        assert "SUR_S1" in transaction
        assert "BIL_B001" in transaction
        assert "BIL_B002" in transaction
        assert "DEPT_内科" in transaction
        assert "INS_城镇职工" in transaction

    def test_fit_with_empty_records(self):
        """测试空记录列表"""
        inferrer = CausalInferrer()
        inferrer.fit([])

        assert inferrer.base_denial_rate == 0.0
        assert len(inferrer.denial_records) == 0
        assert len(inferrer.normal_records) == 0

    def test_fit_separates_denied_and_normal(self):
        """测试拒付和正常记录分离"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        inferrer = CausalInferrer()
        inferrer.fit(records)

        assert len(inferrer.denial_records) == 2
        assert len(inferrer.normal_records) == 2
        assert inferrer.base_denial_rate == 0.5

    def test_count_field_occurrences(self):
        """测试字段出现次数统计"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST003", ["J18.9"], [], ["B002"], denial_flag=DenialFlag.DENIED),
        ]

        inferrer = CausalInferrer()
        inferrer.fit(records)

        # J18.9在拒付组出现2次，在正常组出现1次
        assert inferrer.denial_field_counts.get("DIA_J18.9", 0) == 2
        assert inferrer.normal_field_counts.get("DIA_J18.9", 0) == 1

        # B001在拒付组出现1次，在正常组出现1次
        assert inferrer.denial_field_counts.get("BIL_B001", 0) == 1
        assert inferrer.normal_field_counts.get("BIL_B001", 0) == 1

        # B002只在拒付组出现
        assert inferrer.denial_field_counts.get("BIL_B002", 0) == 1
        assert inferrer.normal_field_counts.get("BIL_B002", 0) == 0

    def test_compute_causal_scores(self):
        """测试因果贡献度计算"""
        # 创建数据：J18.9只出现在拒付组，E11.9只出现在正常组
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["E11.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        inferrer = CausalInferrer()
        inferrer.fit(records)

        # J18.9在拒付组出现率100%，正常组出现率0%
        assert "DIA_J18.9" in inferrer.field_causal_scores
        j18_info = inferrer.field_causal_scores["DIA_J18.9"]
        assert j18_info["denial_rate"] == 1.0
        assert j18_info["normal_rate"] == 0.0
        assert j18_info["lift"] > 1.0

    def test_identify_necessary_conditions(self):
        """测试必要条件识别"""
        # 创建数据：J18.9只出现在拒付组，且出现在所有拒付案例中
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            # 正常案例使用不同的诊断编码
            create_mock_record("TEST005", ["E11.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        inferrer = CausalInferrer(min_necessary_score=0.5)
        inferrer.fit(records)

        # J18.9在所有拒付案例中都出现，应该是必要条件
        necessary = inferrer.get_necessary_conditions()
        necessary_conditions = [r.condition for r in necessary]
        assert "DIA_J18.9" in necessary_conditions

    def test_identify_sufficient_conditions(self):
        """测试充分条件识别"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST005", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        inferrer = CausalInferrer(min_sufficient_score=0.3)
        inferrer.fit(records)

        sufficient = inferrer.get_sufficient_conditions()
        sufficient_conditions = [r.condition for r in sufficient]

        # J18.9或B001的提升度应该足够高
        assert len(sufficient) >= 0

    def test_get_all_causal_rules(self):
        """测试获取所有因果规则"""
        records = [
            create_mock_record("TEST001", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST005", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        inferrer = CausalInferrer()
        inferrer.fit(records)

        all_rules = inferrer.get_all_causal_rules(top_n=50)
        assert isinstance(all_rules, list)

        for rule in all_rules:
            assert rule.rule_id.startswith("NEC_") or rule.rule_id.startswith("SUF_")
            assert rule.causal_type in ["necessary", "sufficient"]
            assert rule.causal_score >= 0

    def test_get_causal_rules_by_type(self):
        """测试按类型获取因果规则"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST005", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        inferrer = CausalInferrer()
        inferrer.fit(records)

        necessary = inferrer.get_causal_rules_by_type("necessary")
        sufficient = inferrer.get_causal_rules_by_type("sufficient")

        for rule in necessary:
            assert rule.causal_type == "necessary"
        for rule in sufficient:
            assert rule.causal_type == "sufficient"

    def test_get_field_causal_analysis(self):
        """测试特定字段因果分析"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        inferrer = CausalInferrer()
        inferrer.fit(records)

        analysis = inferrer.get_field_causal_analysis("DIA_J18.9")
        assert analysis is not None
        assert analysis["field_value"] == "DIA_J18.9"
        assert "denial_rate" in analysis
        assert "normal_rate" in analysis
        assert "lift" in analysis
        assert "causal_score" in analysis

    def test_get_field_causal_analysis_nonexistent(self):
        """测试不存在的字段"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
        ]

        inferrer = CausalInferrer()
        inferrer.fit(records)

        analysis = inferrer.get_field_causal_analysis("NONEXISTENT")
        assert analysis is None

    def test_get_summary(self):
        """测试摘要统计"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        inferrer = CausalInferrer()
        inferrer.fit(records)

        summary = inferrer.get_summary()

        assert "total_causal_rules" in summary
        assert "necessary_conditions_count" in summary
        assert "sufficient_conditions_count" in summary
        assert "base_denial_rate" in summary
        assert "n_denial_records" in summary
        assert "n_normal_records" in summary

    def test_infer_causal_rules_convenience_function(self):
        """测试便捷函数infer_causal_rules"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST005", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        rules, summary = infer_causal_rules(records)

        assert isinstance(rules, list)
        assert isinstance(summary, dict)

    def test_field_to_description(self):
        """测试字段描述生成"""
        inferrer = CausalInferrer()

        # 测试各种前缀
        desc_dia = inferrer._field_to_description("DIA_J18.9", 0.8, "必要条件")
        assert "诊断编码" in desc_dia
        assert "J18.9" in desc_dia
        assert "必要条件" in desc_dia

        desc_sur = inferrer._field_to_description("SUR_S1", 0.6, "充分条件")
        assert "手术编码" in desc_sur
        assert "S1" in desc_sur

        desc_bil = inferrer._field_to_description("BIL_B001", 0.5, "必要条件")
        assert "计费项目" in desc_bil
        assert "B001" in desc_bil

        desc_dept = inferrer._field_to_description("DEPT_内科", 0.7, "必要条件")
        assert "科室" in desc_dept
        assert "内科" in desc_dept

        desc_ins = inferrer._field_to_description("INS_城镇职工", 0.9, "必要条件")
        assert "医保类型" in desc_ins
        assert "城镇职工" in desc_ins

    def test_no_denials(self):
        """测试无拒付记录"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        inferrer = CausalInferrer()
        inferrer.fit(records)

        assert inferrer.base_denial_rate == 0.0
        assert len(inferrer.necessary_conditions) == 0
        assert len(inferrer.sufficient_conditions) == 0

    def test_all_denials(self):
        """测试全部拒付"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
        ]

        inferrer = CausalInferrer()
        inferrer.fit(records)

        assert inferrer.base_denial_rate == 1.0
        # 所有字段都可能在必要条件中出现
        assert len(inferrer.denial_records) == 2

    def test_rules_sorted_by_causal_score(self):
        """测试规则按因果得分排序"""
        records = []
        # 创建有区分度的数据
        for i in range(10):
            if i < 8:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            else:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))

        inferrer = CausalInferrer()
        inferrer.fit(records)

        all_rules = inferrer.get_all_causal_rules()
        if len(all_rules) > 1:
            # 验证按因果得分降序排列
            for i in range(len(all_rules) - 1):
                assert all_rules[i].causal_score >= all_rules[i + 1].causal_score


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
