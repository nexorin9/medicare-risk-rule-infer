"""
医保风控规则反向推断 - 合规自检清单生成器
输入新结算数据（CSV），输出合规自检清单：标记高风险字段，提供整改建议，
生成「提交前自检报告」，帮助医保办在结算前发现潜在拒付项
"""

from typing import List, Dict, Set, Tuple, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
import json
from datetime import datetime
from pathlib import Path

from .data_models import (
    ClaimRecord,
    MiningRule,
    CausalRule,
    MinimalCutSet,
    RiskLevel,
    DenialFlag,
)


class CheckResult(Enum):
    """检查结果"""
    PASS = "pass"  # 通过
    WARNING = "warning"  # 警告
    FAIL = "fail"  # 不通过/高风险


@dataclass
class FieldCheckResult:
    """
    字段检查结果

    Attributes:
        field_name: 字段名称
        field_type: 字段类型（诊断/手术/计费项目/科室/医保类型）
        field_value: 字段值
        check_result: 检查结果
        risk_level: 风险等级
        matched_rules: 匹配的规则ID列表
        suggestions: 整改建议列表
    """
    field_name: str
    field_type: str
    field_value: str
    check_result: CheckResult = CheckResult.PASS
    risk_level: RiskLevel = RiskLevel.LOW
    matched_rules: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "field_name": self.field_name,
            "field_type": self.field_type,
            "field_value": self.field_value,
            "check_result": self.check_result.value,
            "risk_level": self.risk_level.value,
            "matched_rules": self.matched_rules,
            "suggestions": self.suggestions,
        }


@dataclass
class RecordCheckResult:
    """
    结算记录检查结果

    Attributes:
        case_id: 病例ID
        check_result: 整体检查结果
        overall_risk_level: 整体风险等级
        total_fields_checked: 检查的字段总数
        high_risk_fields: 高风险字段列表
        medium_risk_fields: 中风险字段列表
        low_risk_fields: 低风险字段列表
        matched_pattern_rules: 匹配的关联规则列表
        matched_causal_rules: 匹配的因果规则列表
        overall_suggestions: 整体整改建议
        predicted_denial_probability: 预测拒付概率
    """
    case_id: str
    check_result: CheckResult = CheckResult.PASS
    overall_risk_level: RiskLevel = RiskLevel.LOW
    total_fields_checked: int = 0
    high_risk_fields: List[FieldCheckResult] = field(default_factory=list)
    medium_risk_fields: List[FieldCheckResult] = field(default_factory=list)
    low_risk_fields: List[FieldCheckResult] = field(default_factory=list)
    matched_pattern_rules: List[str] = field(default_factory=list)
    matched_causal_rules: List[str] = field(default_factory=list)
    overall_suggestions: List[str] = field(default_factory=list)
    predicted_denial_probability: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "case_id": self.case_id,
            "check_result": self.check_result.value,
            "overall_risk_level": self.overall_risk_level.value,
            "total_fields_checked": self.total_fields_checked,
            "high_risk_fields": [f.to_dict() for f in self.high_risk_fields],
            "medium_risk_fields": [f.to_dict() for f in self.medium_risk_fields],
            "low_risk_fields": [f.to_dict() for f in self.low_risk_fields],
            "matched_pattern_rules": self.matched_pattern_rules,
            "matched_causal_rules": self.matched_causal_rules,
            "overall_suggestions": self.overall_suggestions,
            "predicted_denial_probability": round(self.predicted_denial_probability, 4),
        }


@dataclass
class ComplianceCheckReport:
    """
    合规自检报告

    Attributes:
        title: 报告标题
        generated_at: 生成时间
        total_records: 总检查记录数
        passed_records: 通过记录数
        warning_records: 警告记录数
        failed_records: 不通过记录数
        high_risk_count: 高风险记录数
        medium_risk_count: 中风险记录数
        low_risk_count: 低风险记录数
        record_results: 各记录检查结果
        top_risk_patterns: 高频风险模式
    """
    title: str = "医保结算合规自检报告"
    generated_at: str = ""
    total_records: int = 0
    passed_records: int = 0
    warning_records: int = 0
    failed_records: int = 0
    high_risk_count: int = 0
    medium_risk_count: int = 0
    low_risk_count: int = 0
    record_results: List[RecordCheckResult] = field(default_factory=list)
    top_risk_patterns: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "title": self.title,
            "generated_at": self.generated_at,
            "total_records": self.total_records,
            "passed_records": self.passed_records,
            "warning_records": self.warning_records,
            "failed_records": self.failed_records,
            "high_risk_count": self.high_risk_count,
            "medium_risk_count": self.medium_risk_count,
            "low_risk_count": self.low_risk_count,
            "record_results": [r.to_dict() for r in self.record_results],
            "top_risk_patterns": self.top_risk_patterns,
        }


class ComplianceChecker:
    """合规自检引擎"""

    def __init__(
        self,
        min_confidence_threshold: float = 0.6,
        min_lift_threshold: float = 1.5,
    ):
        """
        初始化合规自检引擎

        Args:
            min_confidence_threshold: 最小置信度阈值，低于此值的规则不纳入检查
            min_lift_threshold: 最小提升度阈值，低于此值的规则不纳入检查
        """
        self.min_confidence_threshold = min_confidence_threshold
        self.min_lift_threshold = min_lift_threshold

        # 加载的规则
        self.pattern_rules: List[MiningRule] = []
        self.causal_rules: List[CausalRule] = []
        self.cutset_rules: List[MinimalCutSet] = []

        # 规则索引（用于快速查找）
        self._pattern_rule_index: Dict[str, List[MiningRule]] = {}  # field_value -> rules
        self._causal_rule_index: Dict[str, List[CausalRule]] = {}  # field_value -> rules
        self._cutset_index: Dict[str, List[MinimalCutSet]] = {}  # field_value -> cutsets

        # 字段前缀映射
        self._field_prefixes: Dict[str, str] = {
            "DIA_": "诊断编码",
            "SUR_": "手术编码",
            "BIL_": "计费项目",
            "DEPT_": "科室",
            "INS_": "医保类型",
        }

    def load_pattern_rules(self, rules: List[MiningRule]) -> None:
        """
        加载关联规则

        Args:
            rules: 关联规则列表
        """
        self.pattern_rules = [
            r for r in rules
            if r.confidence >= self.min_confidence_threshold
            and r.lift >= self.min_lift_threshold
        ]
        self._build_pattern_rule_index()

    def load_causal_rules(self, rules: List[CausalRule]) -> None:
        """
        加载因果规则

        Args:
            rules: 因果规则列表
        """
        self.causal_rules = rules
        self._build_causal_rule_index()

    def load_cutset_rules(self, cutsets: List[MinimalCutSet]) -> None:
        """
        加载最小割集规则

        Args:
            cutsets: 最小割集列表
        """
        self.cutset_rules = cutsets
        self._build_cutset_index()

    def load_rules_from_files(
        self,
        pattern_rules_path: str,
        causal_rules_path: Optional[str] = None,
    ) -> None:
        """
        从文件加载规则

        Args:
            pattern_rules_path: 关联规则JSON文件路径
            causal_rules_path: 因果规则JSON文件路径（可选）
        """
        # 加载关联规则
        with open(pattern_rules_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            rules_data = data.get("rules", [])
            for r in rules_data:
                rule = MiningRule(
                    rule_id=r["rule_id"],
                    antecedent=r["antecedent"],
                    consequent=r["consequent"],
                    support=r["support"],
                    confidence=r["confidence"],
                    lift=r["lift"],
                    risk_level=RiskLevel(r["risk_level"]),
                    description=r["description"],
                    suggestion=r["suggestion"],
                )
                self.pattern_rules.append(rule)

        self._build_pattern_rule_index()

        # 加载因果规则
        if causal_rules_path:
            with open(causal_rules_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                rules_data = data.get("causal_rules", [])
                for r in rules_data:
                    rule = CausalRule(
                        rule_id=r["rule_id"],
                        condition=r["condition"],
                        causal_type=r["causal_type"],
                        causal_score=r["causal_score"],
                        description=r["description"],
                        explanation=r["explanation"],
                    )
                    self.causal_rules.append(rule)

            self._build_causal_rule_index()

    def _build_pattern_rule_index(self) -> None:
        """构建关联规则索引"""
        self._pattern_rule_index = {}

        for rule in self.pattern_rules:
            for field_value in rule.antecedent:
                if field_value not in self._pattern_rule_index:
                    self._pattern_rule_index[field_value] = []
                self._pattern_rule_index[field_value].append(rule)

    def _build_causal_rule_index(self) -> None:
        """构建因果规则索引"""
        self._causal_rule_index = {}

        for rule in self.causal_rules:
            field_value = rule.condition
            if field_value not in self._causal_rule_index:
                self._causal_rule_index[field_value] = []
            self._causal_rule_index[field_value].append(rule)

    def _build_cutset_index(self) -> None:
        """构建割集规则索引"""
        self._cutset_index = {}

        for cutset in self.cutset_rules:
            for field_value in cutset.conditions:
                if field_value not in self._cutset_index:
                    self._cutset_index[field_value] = []
                self._cutset_index[field_value].append(cutset)

    def _record_to_transaction(self, record: ClaimRecord) -> Set[str]:
        """
        将结算记录转换为字段集合

        Args:
            record: 结算记录

        Returns:
            字段集合
        """
        transaction = set()

        # 添加诊断编码
        for code in record.diagnosis_codes:
            transaction.add(f"DIA_{code}")

        # 添加手术编码
        for code in record.surgery_codes:
            transaction.add(f"SUR_{code}")

        # 添加计费项目
        for item in record.billing_items:
            transaction.add(f"BIL_{item}")

        # 添加科室
        if record.department:
            transaction.add(f"DEPT_{record.department}")

        # 添加医保类型
        if record.insurance_type:
            transaction.add(f"INS_{record.insurance_type}")

        return transaction

    def _parse_field_value(self, field_value: str) -> Tuple[str, str]:
        """
        解析字段值

        Args:
            field_value: 字段值，如 "DIA_J44101"

        Returns:
            (字段类型, 字段值)，如 ("诊断编码", "J44101")
        """
        for prefix, name in self._field_prefixes.items():
            if field_value.startswith(prefix):
                return name, field_value[len(prefix):]
        return "未知", field_value

    def check_record(self, record: ClaimRecord) -> RecordCheckResult:
        """
        检查单条结算记录

        Args:
            record: 结算记录

        Returns:
            检查结果
        """
        result = RecordCheckResult(case_id=record.case_id)
        transaction = self._record_to_transaction(record)

        # 统计各字段匹配情况
        all_matched_patterns: Dict[str, MiningRule] = {}
        all_matched_causals: Dict[str, CausalRule] = {}

        # 检查每个字段值
        for field_value in transaction:
            # 检查关联规则
            pattern_rules = self._pattern_rule_index.get(field_value, [])
            for rule in pattern_rules:
                # 检查该规则的所有前件是否都在当前记录中
                if all(fv in transaction for fv in rule.antecedent):
                    # 检查是否已有更高置信度的规则
                    if field_value not in all_matched_patterns or \
                       rule.confidence > all_matched_patterns[field_value].confidence:
                        all_matched_patterns[field_value] = rule

            # 检查因果规则
            causal_rules = self._causal_rule_index.get(field_value, [])
            for rule in causal_rules:
                if field_value not in all_matched_causals or \
                   rule.causal_score > all_matched_causals[field_value].causal_score:
                    all_matched_causals[field_value] = rule

        result.total_fields_checked = len(transaction)

        # 处理匹配的关联规则
        for field_value, rule in all_matched_patterns.items():
            field_type, field_name = self._parse_field_value(field_value)

            field_result = FieldCheckResult(
                field_name=field_name,
                field_type=field_type,
                field_value=field_value,
                check_result=CheckResult.WARNING,
                risk_level=rule.risk_level,
                matched_rules=[rule.rule_id],
                suggestions=[rule.suggestion],
            )

            result.matched_pattern_rules.append(rule.rule_id)

            # 根据风险等级分类
            if rule.risk_level == RiskLevel.HIGH:
                result.high_risk_fields.append(field_result)
            elif rule.risk_level == RiskLevel.MEDIUM:
                result.medium_risk_fields.append(field_result)
            else:
                result.low_risk_fields.append(field_result)

        # 处理匹配的因果规则
        for field_value, rule in all_matched_causals.items():
            # 避免重复
            if any(field_value == f.field_value for f in result.high_risk_fields + result.medium_risk_fields + result.low_risk_fields):
                continue

            field_type, field_name = self._parse_field_value(field_value)

            # 根据因果类型确定风险
            if rule.causal_type == "sufficient":
                risk_level = RiskLevel.HIGH
                check_result = CheckResult.FAIL
            elif rule.causal_type == "necessary":
                risk_level = RiskLevel.MEDIUM
                check_result = CheckResult.WARNING
            else:
                risk_level = RiskLevel.LOW
                check_result = CheckResult.PASS

            field_result = FieldCheckResult(
                field_name=field_name,
                field_type=field_type,
                field_value=field_value,
                check_result=check_result,
                risk_level=risk_level,
                matched_rules=[rule.rule_id],
                suggestions=[rule.explanation],
            )

            result.matched_causal_rules.append(rule.rule_id)

            if risk_level == RiskLevel.HIGH:
                result.high_risk_fields.append(field_result)
            elif risk_level == RiskLevel.MEDIUM:
                result.medium_risk_fields.append(field_result)
            else:
                result.low_risk_fields.append(field_result)

        # 确定整体风险等级和检查结果
        if result.high_risk_fields:
            result.overall_risk_level = RiskLevel.HIGH
            result.check_result = CheckResult.FAIL
        elif result.medium_risk_fields:
            result.overall_risk_level = RiskLevel.MEDIUM
            result.check_result = CheckResult.WARNING
        else:
            result.overall_risk_level = RiskLevel.LOW
            result.check_result = CheckResult.PASS

        # 计算预测拒付概率
        if result.matched_pattern_rules:
            # 使用最高置信度作为预测依据
            max_confidence = max(
                self._get_rule_confidence(rule_id)
                for rule_id in result.matched_pattern_rules
            )
            result.predicted_denial_probability = max_confidence

        # 生成整体整改建议
        result.overall_suggestions = self._generate_overall_suggestions(result)

        return result

    def _get_rule_confidence(self, rule_id: str) -> float:
        """获取规则的置信度"""
        for rule in self.pattern_rules:
            if rule.rule_id == rule_id:
                return rule.confidence
        return 0.0

    def _generate_overall_suggestions(self, result: RecordCheckResult) -> List[str]:
        """
        生成整体整改建议

        Args:
            result: 记录检查结果

        Returns:
            建议列表
        """
        suggestions = []

        if result.high_risk_fields:
            suggestions.append("存在高风险字段，建议在提交前进行复核")

            # 统计高风险字段类型
            high_risk_types = {}
            for field in result.high_risk_fields:
                field_type = field.field_type
                if field_type not in high_risk_types:
                    high_risk_types[field_type] = []
                high_risk_types[field_type].append(field.field_name)

            for field_type, names in high_risk_types.items():
                suggestions.append(f"重点关注{field_type}：{','.join(names[:3])}{'等' if len(names) > 3 else ''}")

        if result.medium_risk_fields:
            suggestions.append("存在中等风险字段，建议核对相关计费与诊断是否符合规范")

        if result.overall_risk_level == RiskLevel.LOW:
            suggestions.append("整体风险较低，可正常提交")

        return suggestions

    def check_records(self, records: List[ClaimRecord]) -> ComplianceCheckReport:
        """
        批量检查结算记录

        Args:
            records: 结算记录列表

        Returns:
            合规自检报告
        """
        report = ComplianceCheckReport()
        report.generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        report.total_records = len(records)

        # 统计高频风险模式
        risk_pattern_counter: Dict[str, int] = {}

        for record in records:
            result = self.check_record(record)
            report.record_results.append(result)

            # 统计通过/警告/不通过
            if result.check_result == CheckResult.PASS:
                report.passed_records += 1
            elif result.check_result == CheckResult.WARNING:
                report.warning_records += 1
            else:
                report.failed_records += 1

            # 统计风险等级
            if result.overall_risk_level == RiskLevel.HIGH:
                report.high_risk_count += 1
            elif result.overall_risk_level == RiskLevel.MEDIUM:
                report.medium_risk_count += 1
            else:
                report.low_risk_count += 1

            # 统计高频风险模式
            for rule_id in result.matched_pattern_rules:
                risk_pattern_counter[rule_id] = risk_pattern_counter.get(rule_id, 0) + 1

        # 计算高频风险模式
        sorted_patterns = sorted(
            risk_pattern_counter.items(),
            key=lambda x: x[1],
            reverse=True
        )
        report.top_risk_patterns = [
            {
                "rule_id": rule_id,
                "count": count,
                "description": self._get_rule_description(rule_id),
            }
            for rule_id, count in sorted_patterns[:10]
        ]

        return report

    def _get_rule_description(self, rule_id: str) -> str:
        """获取规则描述"""
        for rule in self.pattern_rules:
            if rule.rule_id == rule_id:
                return rule.description
        return rule_id

    def export_report_json(self, report: ComplianceCheckReport, filepath: str) -> None:
        """
        导出报告为JSON文件

        Args:
            report: 合规自检报告
            filepath: 输出文件路径
        """
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)

    def format_check_result(self, result: RecordCheckResult) -> str:
        """
        格式化检查结果为可读字符串

        Args:
            result: 记录检查结果

        Returns:
            格式化的字符串
        """
        lines = []
        lines.append(f"\n{'=' * 60}")
        lines.append(f"病例ID: {result.case_id}")
        lines.append(f"检查结果: {result.check_result.value}")
        lines.append(f"整体风险等级: {result.overall_risk_level.value}")
        lines.append(f"预测拒付概率: {result.predicted_denial_probability:.1%}")

        if result.high_risk_fields:
            lines.append(f"\n【高风险字段】（{len(result.high_risk_fields)}个）")
            for field in result.high_risk_fields:
                lines.append(f"  - {field.field_type}{field.field_name}")
                if field.suggestions:
                    lines.append(f"    建议: {field.suggestions[0]}")

        if result.medium_risk_fields:
            lines.append(f"\n【中风险字段】（{len(result.medium_risk_fields)}个）")
            for field in result.medium_risk_fields:
                lines.append(f"  - {field.field_type}{field.field_name}")

        if result.low_risk_fields:
            lines.append(f"\n【低风险字段】（{len(result.low_risk_fields)}个）")
            for field in result.low_risk_fields:
                lines.append(f"  - {field.field_type}{field.field_name}")

        if result.overall_suggestions:
            lines.append(f"\n【整改建议】")
            for suggestion in result.overall_suggestions:
                lines.append(f"  - {suggestion}")

        lines.append(f"{'=' * 60}")
        return "\n".join(lines)

    def format_report_summary(self, report: ComplianceCheckReport) -> str:
        """
        格式化报告摘要

        Args:
            report: 合规自检报告

        Returns:
            格式化的摘要字符串
        """
        lines = []
        lines.append(f"\n{'=' * 60}")
        lines.append(f"  {report.title}")
        lines.append(f"  生成时间: {report.generated_at}")
        lines.append(f"{'=' * 60}")

        lines.append(f"\n【总体统计】")
        lines.append(f"  总检查记录数: {report.total_records}")
        lines.append(f"  通过: {report.passed_records} ({report.passed_records / report.total_records * 100:.1f}%)")
        lines.append(f"  警告: {report.warning_records} ({report.warning_records / report.total_records * 100:.1f}%)")
        lines.append(f"  不通过: {report.failed_records} ({report.failed_records / report.total_records * 100:.1f}%)")

        lines.append(f"\n【风险分布】")
        lines.append(f"  高风险: {report.high_risk_count} 条")
        lines.append(f"  中风险: {report.medium_risk_count} 条")
        lines.append(f"  低风险: {report.low_risk_count} 条")

        if report.top_risk_patterns:
            lines.append(f"\n【高频风险模式】（TOP 5）")
            for i, pattern in enumerate(report.top_risk_patterns[:5], 1):
                lines.append(f"  {i}. {pattern['rule_id']}: {pattern['count']}次")
                lines.append(f"     {pattern['description']}")

        return "\n".join(lines)

    def print_report(self, report: ComplianceCheckReport) -> None:
        """
        打印报告到控制台

        Args:
            report: 合规自检报告
        """
        # 打印摘要
        print(self.format_report_summary(report))

        # 打印高风险记录详情
        high_risk_records = [
            r for r in report.record_results
            if r.check_result == CheckResult.FAIL
        ]

        if high_risk_records:
            print(f"\n【高风险记录详情】（前10条）")
            for result in high_risk_records[:10]:
                print(self.format_check_result(result))


def check_compliance(
    records: List[ClaimRecord],
    pattern_rules_path: str,
    causal_rules_path: Optional[str] = None,
    output_json: Optional[str] = None,
) -> ComplianceCheckReport:
    """
    便捷函数：检查结算记录合规性

    Args:
        records: 结算记录列表
        pattern_rules_path: 关联规则JSON文件路径
        causal_rules_path: 因果规则JSON文件路径（可选）
        output_json: 可选的JSON输出路径

    Returns:
        合规自检报告
    """
    checker = ComplianceChecker()

    # 加载规则
    checker.load_rules_from_files(
        pattern_rules_path=pattern_rules_path,
        causal_rules_path=causal_rules_path,
    )

    # 检查记录
    report = checker.check_records(records)

    # 导出JSON
    if output_json:
        checker.export_report_json(report, output_json)

    return report


if __name__ == "__main__":
    # 测试代码
    from data_loader import DataLoader
    from preprocessor import DataPreprocessor
    from pathlib import Path

    data_dir = Path(__file__).parent.parent / "data"
    csv_file = data_dir / "sample_claims.csv"
    pattern_rules_file = data_dir / "mined_rules.json"
    causal_rules_file = data_dir / "causal_rules.json"

    if csv_file.exists() and pattern_rules_file.exists():
        print("加载数据...")
        loader = DataLoader()
        records = loader.load_csv(str(csv_file))
        print(f"加载了 {len(records)} 条原始记录")

        # 预处理
        preprocessor = DataPreprocessor()
        processed = preprocessor.preprocess(records)
        print(f"预处理后 {len(processed)} 条记录")

        # 创建合规检查器
        print("\n初始化合规自检引擎...")
        checker = ComplianceChecker()

        # 加载规则
        checker.load_rules_from_files(
            pattern_rules_path=str(pattern_rules_file),
            causal_rules_path=str(causal_rules_file) if causal_rules_file.exists() else None,
        )
        print(f"加载了 {len(checker.pattern_rules)} 条关联规则")
        print(f"加载了 {len(checker.causal_rules)} 条因果规则")

        # 执行检查
        print("\n执行合规自检...")
        report = checker.check_records(processed)

        # 打印报告
        checker.print_report(report)

        # 导出报告
        output_file = data_dir.parent / "outputs" / "compliance_report.json"
        output_file.parent.mkdir(exist_ok=True)
        checker.export_report_json(report, str(output_file))
        print(f"\n报告已导出到: {output_file}")
    else:
        print(f"示例数据文件不存在")