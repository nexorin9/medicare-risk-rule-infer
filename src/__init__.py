"""
Medicare Risk Rule Infer - 医保风控规则反向推断与自检台

基于医院历史医保拒付案例库，用规则挖掘与因果推断技术反向推断医保风控规则，
生成可读的「医保风控规则说明书」和「合规自检清单」。
"""

__version__ = "0.1.0"
__author__ = "Medicare Risk Team"

from .data_models import (
    ClaimRecord,
    DenialFlag,
    RiskLevel,
    DenialReason,
    MiningRule,
    CausalRule,
    MinimalCutSet,
    load_denial_reasons,
)
from .data_loader import DataLoader
from .preprocessor import DataPreprocessor
from .pattern_miner import PatternMiner, AssociationRule, FrequentItemset
from .causal_inferrer import CausalInferrer
from .minimal_cutset import MinimalCutsetFinder
from .rule_report_generator import RuleReportGenerator, RuleReport, RuleReportEntry, generate_rule_report
from .compliance_checker import (
    ComplianceChecker,
    ComplianceCheckReport,
    RecordCheckResult,
    FieldCheckResult,
    CheckResult,
)
from .visualizer import HTMLVisualizer, VisualizerConfig

__all__ = [
    "ClaimRecord",
    "DenialFlag",
    "RiskLevel",
    "DenialReason",
    "MiningRule",
    "CausalRule",
    "MinimalCutSet",
    "load_denial_reasons",
    "DataLoader",
    "DataPreprocessor",
    "PatternMiner",
    "AssociationRule",
    "FrequentItemset",
    "CausalInferrer",
    "MinimalCutsetFinder",
    "RuleReportGenerator",
    "RuleReport",
    "RuleReportEntry",
    "generate_rule_report",
    "ComplianceChecker",
    "ComplianceCheckReport",
    "RecordCheckResult",
    "FieldCheckResult",
    "CheckResult",
    "HTMLVisualizer",
    "VisualizerConfig",
]
