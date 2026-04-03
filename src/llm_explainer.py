"""
医保风控规则反向推断 - LLM规则解释与归因模块
调用LLM对挖掘出的核心规则进行归因解释，生成「这条规则背后的医保逻辑」叙述
帮助非专业用户理解规则本质，支持OpenAI/本地模型，提供降级处理
"""

import os
import json
import re
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from .data_models import CausalRule, MiningRule, MinimalCutSet, RiskLevel


class LLMProvider(Enum):
    """LLM提供者"""
    OPENAI = "openai"
    LOCAL = "local"  # 本地模型（如 Ollama）
    FALLBACK = "fallback"  # 降级本地解释


@dataclass
class RuleExplanation:
    """
    规则解释结果

    Attributes:
        rule_id: 规则ID
        original_rule: 原始规则描述
        explanation: LLM生成的解释
        provider: 使用的LLM提供者
        success: 是否成功获取解释
        error: 错误信息（如果失败）
    """
    rule_id: str
    original_rule: str
    explanation: str = ""
    provider: LLMProvider = LLMProvider.FALLBACK
    success: bool = False
    error: str = ""


@dataclass
class ExplanationReport:
    """
    LLM解释报告

    Attributes:
        title: 报告标题
        generated_at: 生成时间
        rules_explained: 解释的规则数
        high_risk_explanations: 高风险规则解释
        medium_risk_explanations: 中风险规则解释
        low_risk_explanations: 低风险规则解释
        all_explanations: 所有解释
        provider_used: 使用的LLM提供者
        summary: 摘要信息
    """
    title: str = "医保风控规则LLM解释报告"
    generated_at: str = ""
    rules_explained: int = 0
    high_risk_explanations: List[RuleExplanation] = field(default_factory=list)
    medium_risk_explanations: List[RuleExplanation] = field(default_factory=list)
    low_risk_explanations: List[RuleExplanation] = field(default_factory=list)
    all_explanations: List[RuleExplanation] = field(default_factory=list)
    provider_used: str = ""
    summary: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "title": self.title,
            "generated_at": self.generated_at,
            "rules_explained": self.rules_explained,
            "high_risk_explanations": [
                {
                    "rule_id": e.rule_id,
                    "original_rule": e.original_rule,
                    "explanation": e.explanation,
                    "provider": e.provider.value,
                    "success": e.success,
                    "error": e.error,
                }
                for e in self.high_risk_explanations
            ],
            "medium_risk_explanations": [
                {
                    "rule_id": e.rule_id,
                    "original_rule": e.original_rule,
                    "explanation": e.explanation,
                    "provider": e.provider.value,
                    "success": e.success,
                    "error": e.error,
                }
                for e in self.medium_risk_explanations
            ],
            "low_risk_explanations": [
                {
                    "rule_id": e.rule_id,
                    "original_rule": e.original_rule,
                    "explanation": e.explanation,
                    "provider": e.provider.value,
                    "success": e.success,
                    "error": e.error,
                }
                for e in self.low_risk_explanations
            ],
            "all_explanations": [
                {
                    "rule_id": e.rule_id,
                    "original_rule": e.original_rule,
                    "explanation": e.explanation,
                    "provider": e.provider.value,
                    "success": e.success,
                    "error": e.error,
                }
                for e in self.all_explanations
            ],
            "provider_used": self.provider_used,
            "summary": self.summary,
        }


class LLMExplainer:
    """LLM规则解释器"""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gpt-4o-mini",
        local_url: str = "http://localhost:11434/v1/chat/completions",
        local_model: str = "llama3",
        timeout: int = 60,
    ):
        """
        初始化LLM解释器

        Args:
            api_key: OpenAI API密钥（如果为None，尝试使用本地模型）
            model: OpenAI模型名称
            local_url: 本地模型API地址
            local_model: 本地模型名称
            timeout: 请求超时时间（秒）
        """
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.model = model
        self.local_url = local_url
        self.local_model = local_model
        self.timeout = timeout
        self.provider: LLMProvider = LLMProvider.FALLBACK

        # 尝试检测可用的LLM
        self._detect_available_provider()

    def _detect_available_provider(self) -> None:
        """检测可用的LLM提供者"""
        if self.api_key:
            self.provider = LLMProvider.OPENAI
            return

        # 尝试检测本地模型
        if self._check_local_model():
            self.provider = LLMProvider.LOCAL
            return

        self.provider = LLMProvider.FALLBACK

    def _check_local_model(self) -> bool:
        """检查本地模型是否可用"""
        try:
            import urllib.request
            req = urllib.request.Request(
                self.local_url.replace("/chat/completions", "/api/tags"),
                method="GET"
            )
            with urllib.request.urlopen(req, timeout=5) as response:
                return response.status == 200
        except Exception:
            return False

    def _call_openai(self, messages: List[Dict[str, str]]) -> Tuple[str, bool, str]:
        """
        调用OpenAI API

        Args:
            messages: 消息列表

        Returns:
            (回复内容, 是否成功, 错误信息)
        """
        try:
            import urllib.request
            import urllib.error

            data = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.3,
                "max_tokens": 500,
            }

            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(data).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                },
                method="POST",
            )

            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
                return (
                    result["choices"][0]["message"]["content"],
                    True,
                    "",
                )

        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8") if e.fp else ""
            return "", False, f"HTTP错误 {e.code}: {error_body}"
        except Exception as e:
            return "", False, f"调用失败: {str(e)}"

    def _call_local_model(self, messages: List[Dict[str, str]]) -> Tuple[str, bool, str]:
        """
        调用本地模型（如 Ollama）

        Args:
            messages: 消息列表

        Returns:
            (回复内容, 是否成功, 错误信息)
        """
        try:
            import urllib.request
            import urllib.error

            # 转换消息格式
            ollama_messages = []
            for msg in messages:
                ollama_messages.append({
                    "role": msg["role"],
                    "content": msg["content"],
                })

            data = {
                "model": self.local_model,
                "messages": ollama_messages,
                "stream": False,
            }

            req = urllib.request.Request(
                self.local_url,
                data=json.dumps(data).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
                return (
                    result["message"]["content"],
                    True,
                    "",
                )

        except urllib.error.HTTPError as e:
            return "", False, f"HTTP错误 {e.code}"
        except Exception as e:
            return "", False, f"本地模型调用失败: {str(e)}"

    def _generate_fallback_explanation(
        self,
        rule_id: str,
        rule_type: str,
        condition: str,
        metrics: Dict[str, Any],
    ) -> str:
        """
        生成降级本地解释（无API Key时）

        Args:
            rule_id: 规则ID
            rule_type: 规则类型
            condition: 条件描述
            metrics: 指标信息

        Returns:
            本地生成的解释
        """
        # 解析条件
        field_type, field_value = self._parse_condition(condition)

        # 生成基于规则的分析
        explanations = []

        if rule_type in ("necessary", "Necessary"):
            explanations.append(
                f"【必要条件分析】{field_type}{field_value}属于必要拒付条件。"
            )
            if "denial_rate" in metrics:
                explanations.append(
                    f"该条件在拒付案例中的出现率为{metrics.get('denial_rate', 0):.1%}，"
                    f"远高于正常案例，表明它是判断拒付的重要依据。"
                )
            explanations.append(
                "这意味着：如果结算中不包含此条件，仍可能正常结算；"
                "但如果包含此条件，则需要重点审查其准确性和合规性。"
            )

        elif rule_type in ("sufficient", "Sufficient"):
            explanations.append(
                f"【充分条件分析】{field_type}{field_value}属于充分拒付条件。"
            )
            lift = metrics.get("lift", 1.0)
            if lift > 1:
                explanations.append(
                    f"出现该条件时拒付风险是平均水平的{lift:.1f}倍，"
                    f"表明该条件与拒付有较强的因果关联。"
                )
            explanations.append(
                "建议对包含此条件的结算案例进行重点审核，"
                "确认诊断和操作的必要性和合规性。"
            )

        elif "cutset" in rule_type.lower():
            explanations.append(
                f"【组合规则分析】{field_type}{field_value}属于组合拒付条件。"
            )
            coverage = metrics.get("coverage", 0)
            explanations.append(
                f"该条件组合在约{coverage:.1%}的拒付案例中出现，"
                "表明这些条件的组合容易触发医保审核规则。"
            )
            explanations.append(
                "建议检查是否存在过度医疗或项目组合异常的情况。"
            )

        else:
            explanations.append(
                f"【规则分析】{field_type}{field_value}与医保拒付风险相关。"
            )
            if "confidence" in metrics:
                explanations.append(
                    f"该规则的置信度为{metrics.get('confidence', 0):.1%}，"
                    f"表明当条件满足时，拒付发生的概率较高。"
                )
            if "lift" in metrics and metrics["lift"] > 1:
                explanations.append(
                    f"提升度为{metrics.get('lift', 0):.2f}，"
                    f"说明该条件能显著提升拒付预测能力。"
                )

        return " ".join(explanations)

    def _parse_condition(self, condition: str) -> Tuple[str, str]:
        """解析条件为类型和值"""
        prefixes = {
            "DIA_": "诊断编码",
            "SUR_": "手术编码",
            "BIL_": "计费项目",
            "DEPT_": "科室",
            "INS_": "医保类型",
        }
        for prefix, name in prefixes.items():
            if condition.startswith(prefix):
                return name, condition[len(prefix):]
        return "字段", condition

    def _build_prompt_for_causal_rule(self, rule: CausalRule) -> str:
        """
        为因果规则构建解释prompt

        Args:
            rule: 因果规则

        Returns:
            解释prompt
        """
        field_type, field_value = self._parse_condition(rule.condition)

        if rule.causal_type == "necessary":
            prompt = f"""请解释以下医保风控规则，用简洁明了的语言帮助医保办和医务科工作人员理解：

规则ID：{rule.rule_id}
规则类型：必要拒付条件
条件内容：{field_type}{field_value}
因果得分：{rule.causal_score:.4f}
规则描述：{rule.description}
规则解释：{rule.explanation}

请从以下角度进行归因解释：
1. 这个条件为什么会导致拒付？（背后的医保政策或审核逻辑）
2. 医务人员在开具处方/医嘱时应该注意什么？
3. 如果遇到这种情况，应该如何整改或申诉？

要求：
- 语言简洁、专业，避免过于技术化的表达
- 重点说明「如何避免」和「如何整改」
- 控制在150字以内
"""
        else:
            lift = 1.0  # 从rule中无法直接获取lift，这里用默认值
            prompt = f"""请解释以下医保风控规则，用简洁明了的语言帮助医保办和医务科工作人员理解：

规则ID：{rule.rule_id}
规则类型：充分拒付条件
条件内容：{field_type}{field_value}
因果得分：{rule.causal_score:.4f}
规则描述：{rule.description}
规则解释：{rule.explanation}

请从以下角度进行归因解释：
1. 这个条件为什么会导致拒付？（背后的医保政策或审核逻辑）
2. 医务人员在开具处方/医嘱时应该注意什么？
3. 如果遇到这种情况，应该如何整改或申诉？

要求：
- 语言简洁、专业，避免过于技术化的表达
- 重点说明「如何避免」和「如何整改」
- 控制在150字以内
"""
        return prompt

    def _build_prompt_for_mining_rule(self, rule: MiningRule) -> str:
        """
        为关联规则构建解释prompt

        Args:
            rule: 关联规则

        Returns:
            解释prompt
        """
        conditions_str = ", ".join(rule.antecedent) if rule.antecedent else rule.description

        prompt = f"""请解释以下医保风控规则，用简洁明了的语言帮助医保办和医务科工作人员理解：

规则ID：{rule.rule_id}
规则类型：关联规则
条件内容：{conditions_str}
支持度：{rule.support:.4f}
置信度：{rule.confidence:.4f}
提升度：{rule.lift:.4f}
风险等级：{rule.risk_level.value}
规则描述：{rule.description}
整改建议：{rule.suggestion}

请从以下角度进行归因解释：
1. 这些条件组合为什么会导致拒付？（背后的医保政策或审核逻辑）
2. 医务人员在开具处方/医嘱时应该注意什么？
3. 如果遇到这种情况，应该如何整改或申诉？

要求：
- 语言简洁、专业，避免过于技术化的表达
- 重点说明「如何避免」和「如何整改」
- 控制在150字以内
"""
        return prompt

    def _build_prompt_for_cutset(self, cutset: MinimalCutSet) -> str:
        """
        为最小割集构建解释prompt

        Args:
            cutset: 最小割集

        Returns:
            解释prompt
        """
        conditions_str = ", ".join(cutset.conditions) if cutset.conditions else cutset.description
        rule_type = "核心规则（必然拒付）" if cutset.is_core else "边缘规则（组合拒付）"

        prompt = f"""请解释以下医保风控规则，用简洁明了的语言帮助医保办和医务科工作人员理解：

规则ID：{cutset.cutset_id}
规则类型：{rule_type}
条件组合：{conditions_str}
覆盖率：{cutset.coverage:.4f}
规则描述：{cutset.description}

请从以下角度进行归因解释：
1. 这些条件组合为什么会导致拒付？（背后的医保政策或审核逻辑）
2. 医务人员在开具处方/医嘱时应该注意什么？
3. 如果遇到这种情况，应该如何整改或申诉？

要求：
- 语言简洁、专业，避免过于技术化的表达
- 重点说明「如何避免」和「如何整改」
- 控制在150字以内
"""
        return prompt

    def explain_causal_rule(self, rule: CausalRule) -> RuleExplanation:
        """
        解释因果规则

        Args:
            rule: 因果规则

        Returns:
            规则解释结果
        """
        explanation = RuleExplanation(
            rule_id=rule.rule_id,
            original_rule=rule.description,
        )

        prompt = self._build_prompt_for_causal_rule(rule)
        messages = [{"role": "user", "content": prompt}]

        if self.provider == LLMProvider.OPENAI:
            content, success, error = self._call_openai(messages)
            explanation.provider = LLMProvider.OPENAI
            if success:
                explanation.explanation = content
                explanation.success = True
            else:
                explanation.error = error
                # 降级到本地解释
                explanation.explanation = self._generate_fallback_explanation(
                    rule.rule_id,
                    rule.causal_type,
                    rule.condition,
                    {"causal_score": rule.causal_score},
                )
                explanation.success = True
                explanation.provider = LLMProvider.FALLBACK

        elif self.provider == LLMProvider.LOCAL:
            content, success, error = self._call_local_model(messages)
            explanation.provider = LLMProvider.LOCAL
            if success:
                explanation.explanation = content
                explanation.success = True
            else:
                explanation.error = error
                explanation.explanation = self._generate_fallback_explanation(
                    rule.rule_id,
                    rule.causal_type,
                    rule.condition,
                    {"causal_score": rule.causal_score},
                )
                explanation.success = True
                explanation.provider = LLMProvider.FALLBACK

        else:
            explanation.provider = LLMProvider.FALLBACK
            explanation.explanation = self._generate_fallback_explanation(
                rule.rule_id,
                rule.causal_type,
                rule.condition,
                {"causal_score": rule.causal_score},
            )
            explanation.success = True

        return explanation

    def explain_mining_rule(self, rule: MiningRule) -> RuleExplanation:
        """
        解释关联规则

        Args:
            rule: 关联规则

        Returns:
            规则解释结果
        """
        explanation = RuleExplanation(
            rule_id=rule.rule_id,
            original_rule=rule.description,
        )

        prompt = self._build_prompt_for_mining_rule(rule)
        messages = [{"role": "user", "content": prompt}]

        if self.provider == LLMProvider.OPENAI:
            content, success, error = self._call_openai(messages)
            explanation.provider = LLMProvider.OPENAI
            if success:
                explanation.explanation = content
                explanation.success = True
            else:
                explanation.error = error
                explanation.explanation = self._generate_fallback_explanation(
                    rule.rule_id,
                    "association",
                    ",".join(rule.antecedent) if rule.antecedent else rule.description,
                    {
                        "support": rule.support,
                        "confidence": rule.confidence,
                        "lift": rule.lift,
                    },
                )
                explanation.success = True
                explanation.provider = LLMProvider.FALLBACK

        elif self.provider == LLMProvider.LOCAL:
            content, success, error = self._call_local_model(messages)
            explanation.provider = LLMProvider.LOCAL
            if success:
                explanation.explanation = content
                explanation.success = True
            else:
                explanation.error = error
                explanation.explanation = self._generate_fallback_explanation(
                    rule.rule_id,
                    "association",
                    ",".join(rule.antecedent) if rule.antecedent else rule.description,
                    {
                        "support": rule.support,
                        "confidence": rule.confidence,
                        "lift": rule.lift,
                    },
                )
                explanation.success = True
                explanation.provider = LLMProvider.FALLBACK

        else:
            explanation.provider = LLMProvider.FALLBACK
            explanation.explanation = self._generate_fallback_explanation(
                rule.rule_id,
                "association",
                ",".join(rule.antecedent) if rule.antecedent else rule.description,
                {
                    "support": rule.support,
                    "confidence": rule.confidence,
                    "lift": rule.lift,
                },
            )
            explanation.success = True

        return explanation

    def explain_cutset(self, cutset: MinimalCutSet) -> RuleExplanation:
        """
        解释最小割集

        Args:
            cutset: 最小割集

        Returns:
            规则解释结果
        """
        explanation = RuleExplanation(
            rule_id=cutset.cutset_id,
            original_rule=cutset.description,
        )

        prompt = self._build_prompt_for_cutset(cutset)
        messages = [{"role": "user", "content": prompt}]

        if self.provider == LLMProvider.OPENAI:
            content, success, error = self._call_openai(messages)
            explanation.provider = LLMProvider.OPENAI
            if success:
                explanation.explanation = content
                explanation.success = True
            else:
                explanation.error = error
                explanation.explanation = self._generate_fallback_explanation(
                    cutset.cutset_id,
                    "cutset",
                    ",".join(cutset.conditions) if cutset.conditions else cutset.description,
                    {"coverage": cutset.coverage},
                )
                explanation.success = True
                explanation.provider = LLMProvider.FALLBACK

        elif self.provider == LLMProvider.LOCAL:
            content, success, error = self._call_local_model(messages)
            explanation.provider = LLMProvider.LOCAL
            if success:
                explanation.explanation = content
                explanation.success = True
            else:
                explanation.error = error
                explanation.explanation = self._generate_fallback_explanation(
                    cutset.cutset_id,
                    "cutset",
                    ",".join(cutset.conditions) if cutset.conditions else cutset.description,
                    {"coverage": cutset.coverage},
                )
                explanation.success = True
                explanation.provider = LLMProvider.FALLBACK

        else:
            explanation.provider = LLMProvider.FALLBACK
            explanation.explanation = self._generate_fallback_explanation(
                cutset.cutset_id,
                "cutset",
                ",".join(cutset.conditions) if cutset.conditions else cutset.description,
                {"coverage": cutset.coverage},
            )
            explanation.success = True

        return explanation

    def explain_rules(
        self,
        causal_rules: Optional[List[CausalRule]] = None,
        mining_rules: Optional[List[MiningRule]] = None,
        cutsets: Optional[List[MinimalCutSet]] = None,
        risk_level_threshold: RiskLevel = RiskLevel.LOW,
    ) -> ExplanationReport:
        """
        批量解释规则

        Args:
            causal_rules: 因果规则列表
            mining_rules: 关联规则列表
            cutsets: 最小割集列表
            risk_level_threshold: 解释的风险等级阈值

        Returns:
            解释报告
        """
        report = ExplanationReport()
        report.generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        report.provider_used = self.provider.value

        # 解释因果规则
        if causal_rules:
            for rule in causal_rules:
                exp = self.explain_causal_rule(rule)
                report.all_explanations.append(exp)
                self._classify_and_append_explanation(report, exp)

        # 解释关联规则
        if mining_rules:
            for rule in mining_rules:
                exp = self.explain_mining_rule(rule)
                report.all_explanations.append(exp)
                self._classify_and_append_explanation(report, exp)

        # 解释最小割集
        if cutsets:
            for cutset in cutsets:
                exp = self.explain_cutset(cutset)
                report.all_explanations.append(exp)
                self._classify_and_append_explanation(report, exp)

        report.rules_explained = len(report.all_explanations)

        # 生成摘要
        report.summary = {
            "total_explained": len(report.all_explanations),
            "high_risk_count": len(report.high_risk_explanations),
            "medium_risk_count": len(report.medium_risk_explanations),
            "low_risk_count": len(report.low_risk_explanations),
            "provider_used": self.provider.value,
            "successful_explanations": sum(1 for e in report.all_explanations if e.success),
            "failed_explanations": sum(1 for e in report.all_explanations if not e.success),
        }

        return report

    def _classify_and_append_explanation(
        self,
        report: ExplanationReport,
        explanation: RuleExplanation,
    ) -> None:
        """将解释分类到高/中/低风险"""
        # 尝试从original_rule中推断风险等级
        if "[高]" in explanation.original_rule or "高风险" in explanation.original_rule:
            report.high_risk_explanations.append(explanation)
        elif "[中]" in explanation.original_rule or "中风险" in explanation.original_rule:
            report.medium_risk_explanations.append(explanation)
        elif "[低]" in explanation.original_rule or "低风险" in explanation.original_rule:
            report.low_risk_explanations.append(explanation)
        else:
            # 默认归为中风险
            report.medium_risk_explanations.append(explanation)

    def export_json(self, filepath: str, report: ExplanationReport) -> None:
        """
        导出解释报告为JSON

        Args:
            filepath: 输出文件路径
            report: 解释报告
        """
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)

    def format_cli_output(self, report: ExplanationReport) -> str:
        """
        格式化CLI输出

        Args:
            report: 解释报告

        Returns:
            格式化的字符串
        """
        lines = []
        lines.append("\n" + "=" * 80)
        lines.append(f"  {report.title}")
        lines.append(f"  生成时间: {report.generated_at}")
        lines.append(f"  使用Provider: {report.provider_used}")
        lines.append("=" * 80)

        # 摘要
        lines.append("\n【摘要】")
        lines.append(f"  总解释规则数: {report.summary.get('total_explained', 0)}")
        lines.append(f"  高风险规则: {report.summary.get('high_risk_count', 0)}")
        lines.append(f"  中风险规则: {report.summary.get('medium_risk_count', 0)}")
        lines.append(f"  低风险规则: {report.summary.get('low_risk_count', 0)}")
        lines.append(f"  成功解释: {report.summary.get('successful_explanations', 0)}")
        lines.append(f"  失败解释: {report.summary.get('failed_explanations', 0)}")

        # 高风险规则
        if report.high_risk_explanations:
            lines.append(f"\n【高风险规则解释】（{len(report.high_risk_explanations)} 条）")
            for exp in report.high_risk_explanations[:10]:
                lines.append(f"\n  [{exp.rule_id}]")
                lines.append(f"  原始规则: {exp.original_rule[:60]}...")
                lines.append(f"  LLM解释: {exp.explanation[:100]}...")

        # 中风险规则
        if report.medium_risk_explanations:
            lines.append(f"\n【中风险规则解释】（{len(report.medium_risk_explanations)} 条）")
            for exp in report.medium_risk_explanations[:10]:
                lines.append(f"\n  [{exp.rule_id}]")
                lines.append(f"  原始规则: {exp.original_rule[:60]}...")
                lines.append(f"  LLM解释: {exp.explanation[:100]}...")

        # 低风险规则
        if report.low_risk_explanations:
            lines.append(f"\n【低风险规则解释】（{len(report.low_risk_explanations)} 条）")
            for exp in report.low_risk_explanations[:5]:
                lines.append(f"\n  [{exp.rule_id}]")
                lines.append(f"  原始规则: {exp.original_rule[:60]}...")
                lines.append(f"  LLM解释: {exp.explanation[:100]}...")

        lines.append("\n" + "=" * 80)

        return "\n".join(lines)


def explain_causal_rules(
    rules: List[CausalRule],
    api_key: Optional[str] = None,
    model: str = "gpt-4o-mini",
) -> ExplanationReport:
    """
    便捷函数：解释因果规则

    Args:
        rules: 因果规则列表
        api_key: OpenAI API密钥
        model: 模型名称

    Returns:
        解释报告
    """
    explainer = LLMExplainer(api_key=api_key, model=model)
    return explainer.explain_rules(causal_rules=rules)


if __name__ == "__main__":
    # 测试代码
    from data_loader import DataLoader
    from preprocessor import DataPreprocessor
    from causal_inferrer import CausalInferrer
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

        # 因果推断
        print("\n执行因果推断...")
        inferrer = CausalInferrer(min_necessary_score=0.5, min_sufficient_score=0.3)
        inferrer.fit(processed)
        causal_rules = inferrer.get_all_causal_rules(top_n=5)

        if causal_rules:
            print("\n尝试获取LLM解释...")
            explainer = LLMExplainer()
            print(f"使用的Provider: {explainer.provider.value}")

            # 解释前3条规则
            report = explainer.explain_rules(causal_rules=causal_rules[:3])

            # 打印结果
            print(explainer.format_cli_output(report))

            # 导出JSON
            output_file = data_dir.parent / "outputs" / "llm_explanation_report.json"
            output_file.parent.mkdir(exist_ok=True)
            explainer.export_json(str(output_file), report)
            print(f"\n报告已导出到: {output_file}")
        else:
            print("未发现因果规则")
    else:
        print(f"示例数据文件不存在: {csv_file}")