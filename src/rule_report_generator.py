"""
医保风控规则反向推断 - 风控规则说明书生成器
将挖掘出的规则转换为可读的「医保风控规则说明书」
按风险等级分类，生成规则列表，支持CLI表格输出和JSON导出
"""

from typing import List, Dict, Set, Tuple, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
import json
from datetime import datetime

from .data_models import (
    ClaimRecord,
    MiningRule,
    CausalRule,
    MinimalCutSet,
    RiskLevel,
    DenialFlag,
)


class RuleSource(Enum):
    """规则来源"""
    PATTERN_MINING = "pattern_mining"  # 关联规则挖掘
    CAUSAL_INFERENCE = "causal_inference"  # 因果推断
    MINIMAL_CUTSET = "minimal_cutset"  # 最小割集


@dataclass
class RuleReportEntry:
    """
    规则说明书条目

    Attributes:
        rule_id: 规则ID
        rule_type: 规则类型（关联规则/因果规则/割集规则）
        source: 规则来源
        description: 规则描述
        trigger_conditions: 触发条件列表
        risk_level: 风险等级
        metrics: 指标信息（支持度、置信度、因果得分等）
        compliance_suggestion: 合规建议
        is_core: 是否为核心规则（仅割集规则有）
    """
    rule_id: str
    rule_type: str
    source: RuleSource
    description: str
    trigger_conditions: List[str] = field(default_factory=list)
    risk_level: RiskLevel = RiskLevel.LOW
    metrics: Dict[str, float] = field(default_factory=dict)
    compliance_suggestion: str = ""
    is_core: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "rule_id": self.rule_id,
            "rule_type": self.rule_type,
            "source": self.source.value,
            "description": self.description,
            "trigger_conditions": self.trigger_conditions,
            "risk_level": self.risk_level.value,
            "metrics": {k: round(v, 4) for k, v in self.metrics.items()},
            "compliance_suggestion": self.compliance_suggestion,
            "is_core": self.is_core,
        }


@dataclass
class RuleReport:
    """
    规则说明书

    Attributes:
        title: 说明书标题
        generated_at: 生成时间
        summary: 摘要信息
        high_risk_rules: 高风险规则列表
        medium_risk_rules: 中风险规则列表
        low_risk_rules: 低风险规则列表
        all_rules: 所有规则列表
    """
    title: str = "医保风控规则说明书"
    generated_at: str = ""
    summary: Dict[str, Any] = field(default_factory=dict)
    high_risk_rules: List[RuleReportEntry] = field(default_factory=list)
    medium_risk_rules: List[RuleReportEntry] = field(default_factory=list)
    low_risk_rules: List[RuleReportEntry] = field(default_factory=list)
    all_rules: List[RuleReportEntry] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "title": self.title,
            "generated_at": self.generated_at,
            "summary": self.summary,
            "high_risk_rules": [r.to_dict() for r in self.high_risk_rules],
            "medium_risk_rules": [r.to_dict() for r in self.medium_risk_rules],
            "low_risk_rules": [r.to_dict() for r in self.low_risk_rules],
            "all_rules": [r.to_dict() for r in self.all_rules],
        }


class RuleReportGenerator:
    """风控规则说明书生成器"""

    def __init__(self):
        """初始化生成器"""
        self.report: Optional[RuleReport] = None
        self._field_prefixes: Dict[str, str] = {
            "DIA_": "诊断编码",
            "SUR_": "手术编码",
            "BIL_": "计费项目",
            "DEPT_": "科室",
            "INS_": "医保类型",
        }

    def _parse_condition(self, condition: str) -> Tuple[str, str]:
        """
        解析条件为（类型，值）

        Args:
            condition: 条件字符串，如 "DIA_J10"

        Returns:
            (类型名称, 值)，如 ("诊断编码", "J10")
        """
        for prefix, name in self._field_prefixes.items():
            if condition.startswith(prefix):
                return name, condition[len(prefix):]
        return "未知", condition

    def _format_conditions(self, conditions: List[str]) -> str:
        """
        格式化条件列表为可读字符串

        Args:
            conditions: 条件列表

        Returns:
            可读的条件描述
        """
        if not conditions:
            return "无"

        formatted = []
        for cond in conditions:
            cond_type, cond_value = self._parse_condition(cond)
            formatted.append(f"{cond_type}{cond_value}")

        return " + ".join(formatted)

    def _determine_risk_level_by_score(
        self,
        score: float,
        threshold_high: float = 0.7,
        threshold_medium: float = 0.4,
    ) -> RiskLevel:
        """
        根据得分确定风险等级

        Args:
            score: 得分（置信度、因果得分等）
            threshold_high: 高风险阈值
            threshold_medium: 中风险阈值

        Returns:
            风险等级
        """
        if score >= threshold_high:
            return RiskLevel.HIGH
        elif score >= threshold_medium:
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.LOW

    def add_pattern_mining_rules(
        self,
        rules: List[MiningRule],
    ) -> None:
        """
        添加关联规则挖掘结果

        Args:
            rules: 挖掘出的规则列表
        """
        if self.report is None:
            self._init_report()

        for rule in rules:
            # 转换触发条件
            trigger_conditions = []
            for item in rule.antecedent:
                cond_type, cond_value = self._parse_condition(item)
                trigger_conditions.append(f"{cond_type}{cond_value}")

            # 构建指标
            metrics = {
                "support": rule.support,
                "confidence": rule.confidence,
                "lift": rule.lift,
            }

            # 构建规则说明书条目
            entry = RuleReportEntry(
                rule_id=rule.rule_id,
                rule_type="关联规则",
                source=RuleSource.PATTERN_MINING,
                description=rule.description,
                trigger_conditions=trigger_conditions,
                risk_level=rule.risk_level,
                metrics=metrics,
                compliance_suggestion=rule.suggestion,
            )

            self._add_entry(entry)

    def add_causal_rules(
        self,
        rules: List[CausalRule],
    ) -> None:
        """
        添加因果推断结果

        Args:
            rules: 因果规则列表
        """
        if self.report is None:
            self._init_report()

        for rule in rules:
            # 解析条件
            cond_type, cond_value = self._parse_condition(rule.condition)

            # 确定因果类型描述
            if rule.causal_type == "necessary":
                causal_type_desc = "必要条件"
            elif rule.causal_type == "sufficient":
                causal_type_desc = "充分条件"
            else:
                causal_type_desc = "因果条件"

            # 风险等级
            risk_level = self._determine_risk_level_by_score(
                rule.causal_score,
                threshold_high=0.6,
                threshold_medium=0.3,
            )

            # 构建描述
            description = f"{causal_type_desc}：{cond_type}{cond_value}，{rule.explanation}"

            # 构建指标
            metrics = {
                "causal_score": rule.causal_score,
            }

            # 合规建议
            if rule.causal_type == "necessary":
                suggestion = f"该条件为必要条件，建议重点核查，确保诊断和操作的准确性"
            elif rule.causal_type == "sufficient":
                suggestion = f"该条件为充分条件，建议关注包含此条件的结算案例"
            else:
                suggestion = "建议对该条件相关结算进行重点审核"

            # 构建条目
            entry = RuleReportEntry(
                rule_id=rule.rule_id,
                rule_type=f"因果规则-{causal_type_desc}",
                source=RuleSource.CAUSAL_INFERENCE,
                description=description,
                trigger_conditions=[f"{cond_type}{cond_value}"],
                risk_level=risk_level,
                metrics=metrics,
                compliance_suggestion=suggestion,
            )

            self._add_entry(entry)

    def add_minimal_cutsets(
        self,
        cutsets: List[MinimalCutSet],
    ) -> None:
        """
        添加最小割集结果

        Args:
            cutsets: 最小割集列表
        """
        if self.report is None:
            self._init_report()

        for cutset in cutsets:
            # 格式化条件
            formatted_conditions = []
            for cond in cutset.conditions:
                cond_type, cond_value = self._parse_condition(cond)
                formatted_conditions.append(f"{cond_type}{cond_value}")

            conditions_str = " + ".join(formatted_conditions)

            # 确定规则类型
            if cutset.is_core:
                rule_type = "核心规则（必然拒付）"
            else:
                rule_type = "边缘规则（组合拒付）"

            # 风险等级
            risk_level = RiskLevel.HIGH if cutset.is_core else RiskLevel.MEDIUM

            # 构建描述
            description = f"{rule_type}：{conditions_str}，在{cutset.coverage:.1%}的拒付案例中出现"

            # 构建指标
            metrics = {
                "coverage": cutset.coverage,
            }

            # 合规建议
            if cutset.is_core:
                suggestion = "该条件组合为高风险核心规则，建议立即排查相关结算案例"
            else:
                suggestion = "该条件组合为边缘规则，建议关注与其他条件的组合情况"

            # 构建条目
            entry = RuleReportEntry(
                rule_id=cutset.cutset_id,
                rule_type=rule_type,
                source=RuleSource.MINIMAL_CUTSET,
                description=description,
                trigger_conditions=formatted_conditions,
                risk_level=risk_level,
                metrics=metrics,
                compliance_suggestion=suggestion,
                is_core=cutset.is_core,
            )

            self._add_entry(entry)

    def _init_report(self) -> None:
        """初始化报告"""
        self.report = RuleReport()
        self.report.generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def _add_entry(self, entry: RuleReportEntry) -> None:
        """添加规则条目到报告"""
        if self.report is None:
            self._init_report()

        # 按风险等级分类
        if entry.risk_level == RiskLevel.HIGH:
            self.report.high_risk_rules.append(entry)
        elif entry.risk_level == RiskLevel.MEDIUM:
            self.report.medium_risk_rules.append(entry)
        else:
            self.report.low_risk_rules.append(entry)

        self.report.all_rules.append(entry)

    def build_report(
        self,
        total_records: int,
        denial_records: int,
    ) -> RuleReport:
        """
        构建报告

        Args:
            total_records: 总记录数
            denial_records: 拒付记录数

        Returns:
            规则说明书
        """
        if self.report is None:
            self._init_report()

        # 计算摘要
        base_denial_rate = denial_records / total_records if total_records > 0 else 0

        self.report.summary = {
            "total_records": total_records,
            "denial_records": denial_records,
            "normal_records": total_records - denial_records,
            "base_denial_rate": round(base_denial_rate, 4),
            "total_rules": len(self.report.all_rules),
            "high_risk_count": len(self.report.high_risk_rules),
            "medium_risk_count": len(self.report.medium_risk_rules),
            "low_risk_count": len(self.report.low_risk_rules),
            "pattern_mining_rules": sum(
                1 for r in self.report.all_rules if r.source == RuleSource.PATTERN_MINING
            ),
            "causal_rules": sum(
                1 for r in self.report.all_rules if r.source == RuleSource.CAUSAL_INFERENCE
            ),
            "cutset_rules": sum(
                1 for r in self.report.all_rules if r.source == RuleSource.MINIMAL_CUTSET
            ),
        }

        return self.report

    def get_report(self) -> Optional[RuleReport]:
        """获取当前报告"""
        return self.report

    def export_json(self, filepath: str) -> None:
        """
        导出报告为JSON文件

        Args:
            filepath: 输出文件路径
        """
        if self.report is None:
            self._init_report()

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.report.to_dict(), f, ensure_ascii=False, indent=2)

    def format_cli_table(
        self,
        rules: List[RuleReportEntry],
        show_metrics: bool = True,
    ) -> str:
        """
        格式化规则列表为CLI表格

        Args:
            rules: 规则列表
            show_metrics: 是否显示指标

        Returns:
            表格字符串
        """
        if not rules:
            return "无规则"

        # 计算列宽
        rule_id_width = max(len(r.rule_id) for r in rules) + 2
        desc_width = 60
        risk_width = 8

        # 表头
        header = (
            f"{'规则ID':<{rule_id_width}}"
            f"{'风险等级':<{risk_width}}"
            f"{'规则描述':<{desc_width}}"
        )

        if show_metrics:
            header += f"{'关键指标':<20}"
            header += f"{'合规建议':<30}"

        lines = [header]
        lines.append("=" * (rule_id_width + risk_width + desc_width + (50 if show_metrics else 0)))

        # 数据行
        for rule in rules:
            # 截断过长的描述
            desc = rule.description[:desc_width-3] + "..." if len(rule.description) > desc_width else rule.description

            # 风险等级标记
            risk_marker = {
                RiskLevel.HIGH: "[高]",
                RiskLevel.MEDIUM: "[中]",
                RiskLevel.LOW: "[低]",
            }.get(rule.risk_level, "[?]")

            line = f"{rule.rule_id:<{rule_id_width}}{risk_marker:<{risk_width}}{desc:<{desc_width}}"

            if show_metrics:
                # 构建指标字符串
                metrics_str = ""
                if "confidence" in rule.metrics:
                    metrics_str += f"置信度:{rule.metrics['confidence']:.1%} "
                elif "causal_score" in rule.metrics:
                    metrics_str += f"因果得分:{rule.metrics['causal_score']:.3f} "
                elif "coverage" in rule.metrics:
                    metrics_str += f"覆盖率:{rule.metrics['coverage']:.1%} "

                if "lift" in rule.metrics:
                    metrics_str += f"提升度:{rule.metrics['lift']:.2f}"

                # 截断建议
                suggestion = rule.compliance_suggestion[:28] + ".." if len(rule.compliance_suggestion) > 30 else rule.compliance_suggestion

                line += f"{metrics_str:<20}{suggestion:<30}"

            lines.append(line)

        return "\n".join(lines)

    def print_report(
        self,
        max_high_risk: int = 20,
        max_medium_risk: int = 20,
        max_low_risk: int = 20,
    ) -> None:
        """
        打印报告到控制台

        Args:
            max_high_risk: 最多显示的高风险规则数
            max_medium_risk: 最多显示的中风险规则数
            max_low_risk: 最多显示的低风险规则数
        """
        if self.report is None:
            self._init_report()

        print("\n" + "=" * 80)
        print(f"  {self.report.title}")
        print(f"  生成时间: {self.report.generated_at}")
        print("=" * 80)

        # 打印摘要
        print("\n【摘要统计】")
        summary = self.report.summary
        print(f"  总记录数: {summary.get('total_records', 0)}")
        print(f"  拒付记录: {summary.get('denial_records', 0)}")
        print(f"  正常记录: {summary.get('normal_records', 0)}")
        print(f"  基础拒付率: {summary.get('base_denial_rate', 0):.1%}")
        print(f"  总规则数: {summary.get('total_rules', 0)}")
        print(f"    - 关联规则: {summary.get('pattern_mining_rules', 0)}")
        print(f"    - 因果规则: {summary.get('causal_rules', 0)}")
        print(f"    - 割集规则: {summary.get('cutset_rules', 0)}")
        print(f"  高风险规则: {summary.get('high_risk_count', 0)}")
        print(f"  中风险规则: {summary.get('medium_risk_count', 0)}")
        print(f"  低风险规则: {summary.get('low_risk_count', 0)}")

        # 打印高风险规则
        if self.report.high_risk_rules:
            print(f"\n【高风险规则】（共 {len(self.report.high_risk_rules)} 条，显示前 {min(max_high_risk, len(self.report.high_risk_rules))} 条）")
            high_risk_display = self.report.high_risk_rules[:max_high_risk]
            print(self.format_cli_table(high_risk_display))

        # 打印中风险规则
        if self.report.medium_risk_rules:
            print(f"\n【中风险规则】（共 {len(self.report.medium_risk_rules)} 条，显示前 {min(max_medium_risk, len(self.report.medium_risk_rules))} 条）")
            medium_risk_display = self.report.medium_risk_rules[:max_medium_risk]
            print(self.format_cli_table(medium_risk_display))

        # 打印低风险规则
        if self.report.low_risk_rules:
            print(f"\n【低风险规则】（共 {len(self.report.low_risk_rules)} 条，显示前 {min(max_low_risk, len(self.report.low_risk_rules))} 条）")
            low_risk_display = self.report.low_risk_rules[:max_low_risk]
            print(self.format_cli_table(low_risk_display))

        print("\n" + "=" * 80)

    def generate_summary_text(self) -> str:
        """
        生成报告摘要文本

        Returns:
            摘要文本
        """
        if self.report is None:
            self._init_report()

        summary = self.report.summary
        lines = [
            f"医保风控规则说明书（{self.report.generated_at}）",
            "",
            "【摘要统计】",
            f"  总记录数: {summary.get('total_records', 0)}",
            f"  拒付记录: {summary.get('denial_records', 0)}",
            f"  正常记录: {summary.get('normal_records', 0)}",
            f"  基础拒付率: {summary.get('base_denial_rate', 0):.1%}",
            "",
            f"共发现 {summary.get('total_rules', 0)} 条风控规则：",
            f"  高风险: {summary.get('high_risk_count', 0)} 条",
            f"  中风险: {summary.get('medium_risk_count', 0)} 条",
            f"  低风险: {summary.get('low_risk_count', 0)} 条",
            "",
            "规则来源：",
            f"  关联规则: {summary.get('pattern_mining_rules', 0)} 条",
            f"  因果规则: {summary.get('causal_rules', 0)} 条",
            f"  割集规则: {summary.get('cutset_rules', 0)} 条",
        ]

        return "\n".join(lines)


def generate_rule_report(
    records: List[ClaimRecord],
    mining_rules: List[MiningRule],
    causal_rules: List[CausalRule],
    cutset_rules: List[MinimalCutSet],
    output_json: Optional[str] = None,
) -> RuleReport:
    """
    便捷函数：生成风控规则说明书

    Args:
        records: 结算记录列表
        mining_rules: 挖掘出的关联规则
        causal_rules: 因果规则
        cutset_rules: 最小割集规则
        output_json: 可选的JSON输出路径

    Returns:
        规则说明书
    """
    generator = RuleReportGenerator()

    # 添加各类规则
    if mining_rules:
        generator.add_pattern_mining_rules(mining_rules)
    if causal_rules:
        generator.add_causal_rules(causal_rules)
    if cutset_rules:
        generator.add_minimal_cutsets(cutset_rules)

    # 构建报告
    denial_records = sum(1 for r in records if r.denial_flag == DenialFlag.DENIED)
    report = generator.build_report(total_records=len(records), denial_records=denial_records)

    # 导出JSON
    if output_json:
        generator.export_json(output_json)

    return report


if __name__ == "__main__":
    # 测试代码
    from data_loader import DataLoader
    from preprocessor import DataPreprocessor
    from pattern_miner import PatternMiner
    from causal_inferrer import CausalInferrer
    from minimal_cutset import MinimalCutsetFinder
    from pathlib import Path

    data_dir = Path(__file__).parent.parent / "data"
    csv_file = data_dir / "sample_claims.csv"

    if csv_file.exists():
        print("加载数据...")
        loader = DataLoader()
        records = loader.load_csv(str(csv_file))
        print(f"加载了 {len(records)} 条原始记录")

        # 预处理
        preprocessor = DataPreprocessor()
        processed = preprocessor.preprocess(records)
        print(f"预处理后 {len(processed)} 条记录")

        # 规则挖掘
        print("\n执行规则挖掘...")
        miner = PatternMiner(min_support=0.05, min_confidence=0.5)
        miner.fit(processed)
        mining_rules = miner.get_mining_rules(top_n=20)

        # 因果推断
        print("执行因果推断...")
        inferrer = CausalInferrer(min_necessary_score=0.5, min_sufficient_score=0.3)
        inferrer.fit(processed)
        causal_rules = inferrer.get_all_causal_rules(top_n=20)

        # 最小割集
        print("识别最小割集...")
        cutset_finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        cutset_finder.fit(processed)
        cutset_rules = cutset_finder.get_all_cutsets(top_n=20)

        # 生成报告
        print("\n生成风控规则说明书...")
        report = generate_rule_report(
            records=processed,
            mining_rules=mining_rules,
            causal_rules=causal_rules,
            cutset_rules=cutset_rules,
        )

        # 打印报告
        generator = RuleReportGenerator()
        generator.report = report
        generator.print_report()

        # 导出JSON
        output_file = data_dir.parent / "outputs" / "rule_report.json"
        output_file.parent.mkdir(exist_ok=True)
        generator.export_json(str(output_file))
        print(f"\n报告已导出到: {output_file}")
    else:
        print(f"示例数据文件不存在: {csv_file}")