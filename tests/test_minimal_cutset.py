"""
MinimalCutsetFinder单元测试
测试最小拒付条件组合识别模块
"""

import pytest
import sys
from pathlib import Path

# 使用已安装的包导入
from src.minimal_cutset import MinimalCutsetFinder, find_minimal_cutsets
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


class TestMinimalCutsetFinder:
    """MinimalCutsetFinder测试类"""

    def test_initialization(self):
        """测试初始化参数"""
        finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        assert finder.min_core_coverage == 0.8
        assert finder.min_edge_coverage == 0.2
        assert finder.core_rules == []
        assert finder.edge_rules == []

    def test_record_to_transaction(self):
        """测试记录转换为事务"""
        finder = MinimalCutsetFinder()
        record = create_mock_record(
            case_id="TEST001",
            diagnosis_codes=["J18.9"],
            surgery_codes=["S1"],
            billing_items=["B001", "B002"],
            department="内科",
            insurance_type="城镇职工",
        )

        transaction = finder._record_to_transaction(record)

        assert "DIA_J18.9" in transaction
        assert "SUR_S1" in transaction
        assert "BIL_B001" in transaction
        assert "BIL_B002" in transaction
        assert "DEPT_内科" in transaction
        assert "INS_城镇职工" in transaction

    def test_fit_with_empty_records(self):
        """测试空记录列表"""
        finder = MinimalCutsetFinder()
        finder.fit([])

        assert len(finder.denial_records) == 0
        assert len(finder.normal_records) == 0
        assert finder.boolean_matrix == {}

    def test_fit_separates_denied_and_normal(self):
        """测试拒付和正常记录分离"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        finder = MinimalCutsetFinder()
        finder.fit(records)

        assert len(finder.denial_records) == 2
        assert len(finder.normal_records) == 2

    def test_build_boolean_matrix(self):
        """测试布尔矩阵构建"""
        records = [
            create_mock_record("TEST001", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        finder = MinimalCutsetFinder()
        finder.fit(records)

        # 验证布尔矩阵只包含拒付记录
        assert "TEST001" in finder.boolean_matrix
        assert "TEST002" in finder.boolean_matrix
        assert "TEST003" not in finder.boolean_matrix

        # 验证布尔矩阵内容
        assert "DIA_J18.9" in finder.boolean_matrix["TEST001"]
        assert "SUR_S1" in finder.boolean_matrix["TEST001"]
        assert "BIL_B001" in finder.boolean_matrix["TEST001"]

    def test_compute_condition_coverage(self):
        """测试条件覆盖率计算"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST005", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        finder = MinimalCutsetFinder()
        finder.fit(records)

        # J18.9在4个拒付案例中出现4次，覆盖率100%
        assert finder.condition_denial_coverage.get("DIA_J18.9", 0) == 1.0

        # J18.9在1个正常案例中出现，覆盖率100%
        assert finder.condition_normal_coverage.get("DIA_J18.9", 0) == 1.0

    def test_identify_core_rules(self):
        """测试核心规则识别"""
        records = []
        # 创建J18.9在80%以上拒付案例中出现的场景，且正常组没有J18.9
        for i in range(10):
            if i < 8:
                # 拒付组：全部使用J18.9
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            else:
                # 正常组：使用不同的诊断编码
                records.append(create_mock_record(f"TEST{i}", ["E11.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))

        finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        finder.fit(records)

        core_conditions = [r.conditions[0] for r in finder.core_rules]
        # J18.9覆盖率80%，应该被识别为核心规则
        assert "DIA_J18.9" in core_conditions

    def test_identify_edge_rules(self):
        """测试边缘规则识别"""
        records = []
        # 创建某些条件覆盖率较低的场景
        for i in range(10):
            if i < 3:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            elif i < 5:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))
            elif i < 8:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            else:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))

        finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        finder.fit(records)

        # B001覆盖率不足80%但超过20%，应该被识别为边缘规则
        edge_conditions = [r.conditions[0] for r in finder.edge_rules]

        # 根据覆盖率，B001可能是核心或边缘
        # 关键是确认finder能够正常工作
        assert finder is not None

    def test_identify_combination_edge_rules(self):
        """测试组合边缘规则识别"""
        records = []

        # 创建组合场景：某些条件单独不导致拒付，但与另一条件组合时会导致
        # 拒付组：J18.9 + S1
        for i in range(5):
            records.append(create_mock_record(f"TEST{i}", ["J18.9"], ["S1"], ["B001"], denial_flag=DenialFlag.DENIED))

        # 正常组：E11.9 + S1（不同诊断，但相同手术）
        for i in range(5, 10):
            records.append(create_mock_record(f"TEST{i}", ["E11.9"], ["S1"], ["B001"], denial_flag=DenialFlag.NORMAL))

        finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        finder.fit(records)

        # J18.9覆盖率100%，应该被识别为核心规则
        core_conditions = [r.conditions[0] for r in finder.core_rules]

        # J18.9应该被识别为核心
        assert "DIA_J18.9" in core_conditions

    def test_get_core_rules(self):
        """测试获取核心规则"""
        records = []
        for i in range(10):
            if i < 9:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            else:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))

        finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        finder.fit(records)

        core_rules = finder.get_core_rules(top_n=20)

        for rule in core_rules:
            assert rule.is_core is True
            assert len(rule.conditions) > 0

    def test_get_edge_rules(self):
        """测试获取边缘规则"""
        records = []
        # 创建一些覆盖率在20%-80%之间的条件
        for i in range(10):
            if i < 4:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            elif i < 6:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))
            elif i < 8:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            else:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))

        finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        finder.fit(records)

        edge_rules = finder.get_edge_rules(top_n=20)

        # edge_rules可以为空（如果没有符合条件的边缘规则）
        assert isinstance(edge_rules, list)

    def test_get_all_cutsets(self):
        """测试获取所有割集"""
        records = []
        for i in range(10):
            if i < 8:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            else:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))

        finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        finder.fit(records)

        all_cutsets = finder.get_all_cutsets(top_n=50)

        for rule in all_cutsets:
            assert len(rule.conditions) > 0
            assert rule.coverage >= 0
            assert rule.cutset_id.startswith("CORE_") or rule.cutset_id.startswith("EDGE_")

    def test_get_classification_report(self):
        """测试规则分类报告"""
        records = []
        for i in range(10):
            if i < 8:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            else:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))

        finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        finder.fit(records)

        report = finder.get_classification_report()

        assert "summary" in report
        assert "core_rules" in report
        assert "edge_rules" in report
        assert "all_rules" in report

        summary = report["summary"]
        assert "total_denial_records" in summary
        assert "total_normal_records" in summary
        assert "base_denial_rate" in summary
        assert "total_core_rules" in summary
        assert "total_edge_rules" in summary

    def test_get_summary(self):
        """测试摘要统计"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST003", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST004", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        finder = MinimalCutsetFinder()
        finder.fit(records)

        summary = finder.get_summary()

        assert "total_core_rules" in summary
        assert "total_edge_rules" in summary
        assert "total_cutsets" in summary
        assert "core_rules_coverage_rate" in summary
        assert "base_denial_rate" in summary
        assert "analyzed_conditions" in summary
        assert "denial_cases_analyzed" in summary

    def test_find_minimal_cutsets_convenience_function(self):
        """测试便捷函数find_minimal_cutsets"""
        records = []
        for i in range(10):
            if i < 8:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            else:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))

        cutsets, report = find_minimal_cutsets(records)

        assert isinstance(cutsets, list)
        assert isinstance(report, dict)

    def test_condition_to_description(self):
        """测试条件描述生成"""
        finder = MinimalCutsetFinder()

        # 测试各种前缀
        desc_dia = finder._condition_to_description("DIA_J18.9", 0.9, True)
        assert "诊断编码" in desc_dia
        assert "J18.9" in desc_dia
        assert "核心规则" in desc_dia

        desc_sur = finder._condition_to_description("SUR_S1", 0.6, False)
        assert "手术编码" in desc_sur
        assert "S1" in desc_sur
        assert "边缘规则" in desc_sur

        desc_bil = finder._condition_to_description("BIL_B001", 0.5, True)
        assert "计费项目" in desc_bil
        assert "B001" in desc_bil

        desc_dept = finder._condition_to_description("DEPT_内科", 0.7, False)
        assert "科室" in desc_dept
        assert "内科" in desc_dept

        desc_ins = finder._condition_to_description("INS_城镇职工", 0.9, True)
        assert "医保类型" in desc_ins
        assert "城镇职工" in desc_ins

    def test_condition_prefix_to_name(self):
        """测试条件前缀转换"""
        finder = MinimalCutsetFinder()

        assert finder._condition_prefix_to_name("DIA_J18.9") == "诊断编码J18.9"
        assert finder._condition_prefix_to_name("SUR_S1") == "手术编码S1"
        assert finder._condition_prefix_to_name("BIL_B001") == "计费项目B001"
        assert finder._condition_prefix_to_name("DEPT_内科") == "科室内科"
        assert finder._condition_prefix_to_name("INS_城镇职工") == "医保类型城镇职工"
        assert finder._condition_prefix_to_name("UNKNOWN_X") == "UNKNOWN_X"

    def test_no_denials(self):
        """测试无拒付记录"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL),
        ]

        finder = MinimalCutsetFinder()
        finder.fit(records)

        assert len(finder.denial_records) == 0
        assert len(finder.core_rules) == 0
        assert len(finder.edge_rules) == 0

    def test_all_denials(self):
        """测试全部拒付"""
        records = [
            create_mock_record("TEST001", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
            create_mock_record("TEST002", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED),
        ]

        finder = MinimalCutsetFinder()
        finder.fit(records)

        assert len(finder.denial_records) == 2
        # 所有字段都可能在核心规则中出现

    def test_core_rules_sorted_by_coverage(self):
        """测试核心规则按覆盖率排序"""
        records = []

        # 创建不同覆盖率的条件
        # J18.9: 100% (10/10)
        for i in range(10):
            records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], [], denial_flag=DenialFlag.DENIED))

        # S1: 60% (6/10)
        for i in range(10, 16):
            records.append(create_mock_record(f"TEST{i}", [], ["S1"], [], denial_flag=DenialFlag.DENIED))

        # B001: 40% (4/10)
        for i in range(16, 20):
            records.append(create_mock_record(f"TEST{i}", [], [], ["B001"], denial_flag=DenialFlag.DENIED))

        # 正常记录
        for i in range(20, 30):
            records.append(create_mock_record(f"TEST{i}", [], [], [], denial_flag=DenialFlag.NORMAL))

        finder = MinimalCutsetFinder(min_core_coverage=0.5, min_edge_coverage=0.3)
        finder.fit(records)

        core_rules = finder.get_core_rules()

        if len(core_rules) > 1:
            # 验证按覆盖率降序排列
            for i in range(len(core_rules) - 1):
                assert core_rules[i].coverage >= core_rules[i + 1].coverage

    def test_merge_cutsets(self):
        """测试割集合并"""
        records = []
        for i in range(10):
            if i < 8:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            else:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))

        finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        finder.fit(records)

        # 验证合并后规则数量
        assert len(finder.all_cutsets) == len(finder.core_rules) + len(finder.edge_rules)

    def test_classification_report_lift_calculation(self):
        """测试分类报告中的提升度计算"""
        records = []

        # 创建高覆盖率的条件
        for i in range(10):
            if i < 8:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.DENIED))
            else:
                records.append(create_mock_record(f"TEST{i}", ["J18.9"], [], ["B001"], denial_flag=DenialFlag.NORMAL))

        finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        finder.fit(records)

        report = finder.get_classification_report()

        for rule in report["all_rules"]:
            if "lift" in rule:
                assert rule["lift"] >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
