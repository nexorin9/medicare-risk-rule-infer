"""
医保风控规则反向推断 - 数据模型
定义结算记录、拒付记录、规则等相关数据结构
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from enum import Enum
import json


class DenialFlag(Enum):
    """拒付标志"""
    NORMAL = "0"  # 正常结算
    DENIED = "1"  # 被拒付


class RiskLevel(Enum):
    """风险等级"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass
class ClaimRecord:
    """
    结算记录数据模型

    Attributes:
        case_id: 病例ID
        diagnosis_codes: 诊断编码列表（ICD-10）
        surgery_codes: 手术操作编码列表
        billing_items: 计费项目编码列表
        total_amount: 总金额（元）
        item_count: 项目数量
        denial_flag: 拒付标志（0-正常，1-拒付）
        denial_reason_codes: 拒付原因代码列表
        department: 科室
        doctor_id: 医生ID
        admission_date: 入院日期
        discharge_date: 出院日期
        insurance_type: 医保类型
    """
    case_id: str
    diagnosis_codes: List[str] = field(default_factory=list)
    surgery_codes: List[str] = field(default_factory=list)
    billing_items: List[str] = field(default_factory=list)
    total_amount: float = 0.0
    item_count: int = 0
    denial_flag: DenialFlag = DenialFlag.NORMAL
    denial_reason_codes: List[str] = field(default_factory=list)
    department: str = ""
    doctor_id: str = ""
    admission_date: str = ""
    discharge_date: str = ""
    insurance_type: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "case_id": self.case_id,
            "diagnosis_codes": self.diagnosis_codes,
            "surgery_codes": self.surgery_codes,
            "billing_items": self.billing_items,
            "total_amount": self.total_amount,
            "item_count": self.item_count,
            "denial_flag": self.denial_flag.value,
            "denial_reason_codes": self.denial_reason_codes,
            "department": self.department,
            "doctor_id": self.doctor_id,
            "admission_date": self.admission_date,
            "discharge_date": self.discharge_date,
            "insurance_type": self.insurance_type,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ClaimRecord":
        """从字典创建"""
        denial_flag = DenialFlag(data.get("denial_flag", "0"))
        return cls(
            case_id=data["case_id"],
            diagnosis_codes=data.get("diagnosis_codes", []),
            surgery_codes=data.get("surgery_codes", []),
            billing_items=data.get("billing_items", []),
            total_amount=float(data.get("total_amount", 0.0)),
            item_count=int(data.get("item_count", 0)),
            denial_flag=denial_flag,
            denial_reason_codes=data.get("denial_reason_codes", []),
            department=data.get("department", ""),
            doctor_id=data.get("doctor_id", ""),
            admission_date=data.get("admission_date", ""),
            discharge_date=data.get("discharge_date", ""),
            insurance_type=data.get("insurance_type", ""),
        )


@dataclass
class DenialReason:
    """
    拒付原因数据模型

    Attributes:
        code: 拒付原因代码
        description: 拒付原因描述
        category: 拒付类别
        suggestion: 整改建议
    """
    code: str
    description: str
    category: str
    suggestion: str


@dataclass
class MiningRule:
    """
    挖掘出的规则数据模型

    Attributes:
        rule_id: 规则ID
        antecedent: 前件（条件）
        consequent: 后件（结果）
        support: 支持度
        confidence: 置信度
        lift: 提升度
        risk_level: 风险等级
        description: 规则描述
        suggestion: 整改建议
    """
    rule_id: str
    antecedent: List[str] = field(default_factory=list)
    consequent: str = ""
    support: float = 0.0
    confidence: float = 0.0
    lift: float = 0.0
    risk_level: RiskLevel = RiskLevel.LOW
    description: str = ""
    suggestion: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "rule_id": self.rule_id,
            "antecedent": self.antecedent,
            "consequent": self.consequent,
            "support": round(self.support, 4),
            "confidence": round(self.confidence, 4),
            "lift": round(self.lift, 4),
            "risk_level": self.risk_level.value,
            "description": self.description,
            "suggestion": self.suggestion,
        }


@dataclass
class CausalRule:
    """
    因果规则数据模型

    Attributes:
        rule_id: 规则ID
        condition: 条件
        causal_type: 因果类型（necessary-必要条件，sufficient-充分条件）
        causal_score: 因果贡献度
        description: 描述
        explanation: 解释
    """
    rule_id: str
    condition: str
    causal_type: str  # "necessary" or "sufficient"
    causal_score: float = 0.0
    description: str = ""
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "rule_id": self.rule_id,
            "condition": self.condition,
            "causal_type": self.causal_type,
            "causal_score": round(self.causal_score, 4),
            "description": self.description,
            "explanation": self.explanation,
        }


@dataclass
class MinimalCutSet:
    """
    最小割集数据模型

    Attributes:
        cutset_id: 割集ID
        conditions: 条件组合
        is_core: 是否为核心规则（必然拒付）
        coverage: 覆盖率
        description: 描述
    """
    cutset_id: str
    conditions: List[str] = field(default_factory=list)
    is_core: bool = False
    coverage: float = 0.0
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "cutset_id": self.cutset_id,
            "conditions": self.conditions,
            "is_core": self.is_core,
            "coverage": round(self.coverage, 4),
            "description": self.description,
        }


def load_denial_reasons(filepath: str) -> Dict[str, DenialReason]:
    """
    加载拒付原因代码对照表

    Args:
        filepath: JSON文件路径

    Returns:
        拒付原因代码字典 {code: DenialReason}
    """
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    reasons = {}
    for item in data.get("denial_reasons", []):
        reason = DenialReason(
            code=item["code"],
            description=item["description"],
            category=item["category"],
            suggestion=item["suggestion"],
        )
        reasons[item["code"]] = reason

    return reasons
