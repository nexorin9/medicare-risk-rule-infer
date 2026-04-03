"""
医保风控规则反向推断 - HTML可视化报告模块
生成规则网络图、风险热力图、规则分类仪表盘
支持在浏览器中打开的交互式HTML报告
"""

from typing import List, Dict, Set, Optional, Any, Tuple
from dataclasses import dataclass
from pathlib import Path
import json
from collections import Counter, defaultdict
from datetime import datetime

from .data_models import (
    ClaimRecord,
    MiningRule,
    CausalRule,
    MinimalCutSet,
    RiskLevel,
    DenialFlag,
)
from .rule_report_generator import RuleReport, RuleReportEntry, RuleSource


@dataclass
class VisualizerConfig:
    """可视化配置"""
    title: str = "医保风控规则可视化报告"
    output_dir: str = "outputs"
    max_rules_display: int = 50
    max_itemsets_display: int = 100
    heatmap_threshold: float = 0.3  # 热力图风险阈值
    network_edge_threshold: float = 0.5  # 网络图边阈值（置信度）


class HTMLVisualizer:
    """HTML可视化器"""

    # 字段类型前缀到中文名称的映射
    FIELD_PREFIX_MAP = {
        "DIA_": "诊断",
        "SUR_": "手术",
        "BIL_": "计费项目",
        "DEPT_": "科室",
        "INS_": "医保类型",
    }

    # 风险等级颜色
    RISK_COLORS = {
        RiskLevel.HIGH: "#dc2626",
        RiskLevel.MEDIUM: "#f59e0b",
        RiskLevel.LOW: "#22c55e",
    }

    # 风险等级背景色（浅色）
    RISK_BG_COLORS = {
        RiskLevel.HIGH: "#fee2e2",
        RiskLevel.MEDIUM: "#fef3c7",
        RiskLevel.LOW: "#dcfce7",
    }

    def __init__(self, config: Optional[VisualizerConfig] = None):
        """初始化可视化器"""
        self.config = config or VisualizerConfig()
        self.report: Optional[RuleReport] = None
        self.mining_rules: List[MiningRule] = []
        self.causal_rules: List[CausalRule] = []
        self.cutset_rules: List[MinimalCutSet] = []
        self.records: List[ClaimRecord] = []

        # 网络图数据
        self.network_nodes: List[Dict[str, Any]] = []
        self.network_edges: List[Dict[str, Any]] = []

        # 热力图数据
        self.heatmap_data: Dict[str, Dict[str, float]] = {}

        # 统计数据
        self.stats: Dict[str, Any] = {}

    def set_data(
        self,
        report: RuleReport,
        mining_rules: List[MiningRule],
        causal_rules: List[CausalRule],
        cutset_rules: List[MinimalCutSet],
        records: List[ClaimRecord],
    ) -> "HTMLVisualizer":
        """
        设置可视化数据

        Args:
            report: 规则说明书
            mining_rules: 挖掘出的关联规则
            causal_rules: 因果规则
            cutset_rules: 最小割集规则
            records: 原始结算记录

        Returns:
            self
        """
        self.report = report
        self.mining_rules = mining_rules
        self.causal_rules = causal_rules
        self.cutset_rules = cutset_rules
        self.records = records

        # 计算统计数据
        self._compute_statistics()

        # 构建网络图
        self._build_network_graph()

        # 构建热力图
        self._build_heatmap()

        return self

    def _compute_statistics(self) -> None:
        """计算统计数据"""
        total = len(self.records)
        denial_count = sum(1 for r in self.records if r.denial_flag == DenialFlag.DENIED)
        normal_count = total - denial_count

        # 统计各类型规则的字段分布
        field_type_counter = Counter()
        for rule in self.mining_rules:
            for item in rule.antecedent:
                prefix = item.split("_")[0] if "_" in item else ""
                field_type_counter[prefix] += 1

        # 统计高风险字段
        high_risk_fields: Dict[str, List[str]] = defaultdict(list)
        for rule in self.mining_rules:
            if rule.risk_level == RiskLevel.HIGH:
                for item in rule.antecedent:
                    field_type = item.split("_")[0] if "_" in item else ""
                    high_risk_fields[field_type].append(item)

        self.stats = {
            "total_records": total,
            "denial_records": denial_count,
            "normal_records": normal_count,
            "denial_rate": denial_count / total if total > 0 else 0,
            "total_rules": len(self.mining_rules),
            "high_risk_count": sum(1 for r in self.mining_rules if r.risk_level == RiskLevel.HIGH),
            "medium_risk_count": sum(1 for r in self.mining_rules if r.risk_level == RiskLevel.MEDIUM),
            "low_risk_count": sum(1 for r in self.mining_rules if r.risk_level == RiskLevel.LOW),
            "field_type_distribution": dict(field_type_counter),
            "high_risk_fields": {k: list(set(v)) for k, v in high_risk_fields.items()},
            "avg_confidence": sum(r.confidence for r in self.mining_rules) / len(self.mining_rules) if self.mining_rules else 0,
            "avg_lift": sum(r.lift for r in self.mining_rules) / len(self.mining_rules) if self.mining_rules else 0,
        }

    def _build_network_graph(self) -> None:
        """构建规则网络图数据"""
        self.network_nodes = []
        self.network_edges = []

        # 添加节点（字段）
        all_fields: Set[str] = set()
        for rule in self.mining_rules[:self.config.max_rules_display]:
            for item in rule.antecedent:
                all_fields.add(item)

        # 为每个字段创建节点
        field_counts = Counter()
        for rule in self.mining_rules:
            for item in rule.antecedent:
                field_counts[item] += 1

        for field in all_fields:
            prefix = field.split("_")[0] if "_" in item else ""
            display_name = self._field_to_display_name(field)

            # 计算节点大小（基于出现频次）
            weight = field_counts.get(field, 1)
            node_size = min(weight * 3 + 10, 50)

            # 计算风险等级（基于包含该字段的高风险规则数）
            risk_score = sum(
                1 for r in self.mining_rules
                if field in r.antecedent and r.risk_level == RiskLevel.HIGH
            )

            self.network_nodes.append({
                "id": field,
                "label": display_name,
                "size": node_size,
                "risk_score": risk_score,
                "type": prefix,
                "count": weight,
            })

        # 添加边（规则中的字段关联）
        edge_map: Dict[Tuple[str, str], float] = defaultdict(float)
        for rule in self.mining_rules[:self.config.max_rules_display]:
            items = sorted(rule.antecedent)
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    edge_key = (items[i], items[j])
                    edge_map[edge_key] = max(edge_map[edge_key], rule.confidence)

        for (field1, field2), confidence in edge_map.items():
            if confidence >= self.config.network_edge_threshold:
                self.network_edges.append({
                    "source": field1,
                    "target": field2,
                    "weight": confidence,
                    "label": f"{confidence:.0%}",
                })

    def _build_heatmap(self) -> None:
        """构建风险热力图数据"""
        # 构建字段类型 × 风险等级 的热力图矩阵
        field_types = ["DIA_", "SUR_", "BIL_", "DEPT_", "INS_"]

        self.heatmap_data = {
            "types": field_types,
            "matrix": [],
            "labels": [],
        }

        # 计算每个字段类型在各风险等级中的规则数
        for field_type in field_types:
            row = {
                "type": self.FIELD_PREFIX_MAP.get(field_type, field_type),
                "high_risk": 0,
                "medium_risk": 0,
                "low_risk": 0,
                "total": 0,
            }

            for rule in self.mining_rules:
                has_this_type = any(item.startswith(field_type) for item in rule.antecedent)
                if has_this_type:
                    row["total"] += 1
                    if rule.risk_level == RiskLevel.HIGH:
                        row["high_risk"] += 1
                    elif rule.risk_level == RiskLevel.MEDIUM:
                        row["medium_risk"] += 1
                    else:
                        row["low_risk"] += 1

            self.heatmap_data["matrix"].append(row)

        # 标签
        self.heatmap_data["labels"] = ["高风险", "中风险", "低风险", "合计"]

    def _field_to_display_name(self, field: str) -> str:
        """将字段转换为显示名称"""
        if "_" in field:
            prefix, value = field.split("_", 1)
            prefix_name = self.FIELD_PREFIX_MAP.get(prefix + "_", prefix)
            return f"{prefix_name}:{value}"
        return field

    def generate_html_report(self) -> str:
        """
        生成完整的HTML报告

        Returns:
            HTML字符串
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{self.config.title}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }}

        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}

        .header {{
            background: white;
            border-radius: 16px;
            padding: 30px;
            margin-bottom: 24px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.1);
        }}

        .header h1 {{
            color: #1f2937;
            font-size: 28px;
            margin-bottom: 10px;
        }}

        .header .meta {{
            color: #6b7280;
            font-size: 14px;
        }}

        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}

        .stat-card {{
            background: white;
            border-radius: 12px;
            padding: 20px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.08);
        }}

        .stat-card .label {{
            color: #6b7280;
            font-size: 13px;
            margin-bottom: 8px;
        }}

        .stat-card .value {{
            font-size: 32px;
            font-weight: 700;
            color: #1f2937;
        }}

        .stat-card .value.denial {{
            color: #dc2626;
        }}

        .stat-card .value.rate {{
            color: #f59e0b;
        }}

        .dashboard-grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 24px;
            margin-bottom: 24px;
        }}

        @media (max-width: 1024px) {{
            .dashboard-grid {{
                grid-template-columns: 1fr;
            }}
        }}

        .card {{
            background: white;
            border-radius: 16px;
            padding: 24px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.08);
        }}

        .card h2 {{
            color: #1f2937;
            font-size: 18px;
            margin-bottom: 20px;
            padding-bottom: 12px;
            border-bottom: 2px solid #f3f4f6;
        }}

        .section {{
            margin-bottom: 24px;
        }}

        .section h3 {{
            color: #374151;
            font-size: 16px;
            margin-bottom: 12px;
        }}

        /* 规则网络图 */
        .network-container {{
            position: relative;
            height: 400px;
            background: #f9fafb;
            border-radius: 8px;
            overflow: hidden;
        }}

        #network-graph {{
            width: 100%;
            height: 100%;
        }}

        .network-legend {{
            display: flex;
            gap: 20px;
            margin-top: 12px;
            flex-wrap: wrap;
        }}

        .legend-item {{
            display: flex;
            align-items: center;
            gap: 6px;
            font-size: 13px;
            color: #6b7280;
        }}

        .legend-dot {{
            width: 12px;
            height: 12px;
            border-radius: 50%;
        }}

        /* 热力图 */
        .heatmap-table {{
            width: 100%;
            border-collapse: collapse;
        }}

        .heatmap-table th,
        .heatmap-table td {{
            padding: 12px;
            text-align: center;
            border: 1px solid #e5e7eb;
        }}

        .heatmap-table th {{
            background: #f9fafb;
            color: #374151;
            font-weight: 600;
        }}

        .heatmap-table td:first-child {{
            text-align: left;
            font-weight: 500;
            background: #f9fafb;
        }}

        .heatmap-cell {{
            border-radius: 6px;
            padding: 8px 12px;
            font-weight: 600;
        }}

        .heatmap-cell.high {{
            background: #fee2e2;
            color: #991b1b;
        }}

        .heatmap-cell.medium {{
            background: #fef3c7;
            color: #92400e;
        }}

        .heatmap-cell.low {{
            background: #dcfce7;
            color: #166534;
        }}

        /* 规则列表 */
        .rules-list {{
            max-height: 400px;
            overflow-y: auto;
        }}

        .rule-item {{
            padding: 16px;
            border-radius: 8px;
            margin-bottom: 12px;
            border-left: 4px solid;
        }}

        .rule-item.high {{
            background: #fef2f2;
            border-color: #dc2626;
        }}

        .rule-item.medium {{
            background: #fffbeb;
            border-color: #f59e0b;
        }}

        .rule-item.low {{
            background: #f0fdf4;
            border-color: #22c55e;
        }}

        .rule-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 8px;
        }}

        .rule-id {{
            font-weight: 600;
            color: #1f2937;
            font-size: 14px;
        }}

        .risk-badge {{
            padding: 4px 10px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: 600;
        }}

        .risk-badge.high {{
            background: #dc2626;
            color: white;
        }}

        .risk-badge.medium {{
            background: #f59e0b;
            color: white;
        }}

        .risk-badge.low {{
            background: #22c55e;
            color: white;
        }}

        .rule-desc {{
            color: #4b5563;
            font-size: 14px;
            margin-bottom: 8px;
        }}

        .rule-metrics {{
            display: flex;
            gap: 16px;
            font-size: 13px;
            color: #6b7280;
        }}

        .rule-metric {{
            display: flex;
            align-items: center;
            gap: 4px;
        }}

        .rule-suggestion {{
            margin-top: 10px;
            padding: 10px;
            background: rgba(0,0,0,0.03);
            border-radius: 6px;
            font-size: 13px;
            color: #374151;
        }}

        /* 风险仪表盘 */
        .dashboard-pie {{
            display: flex;
            align-items: center;
            gap: 24px;
        }}

        .pie-chart {{
            width: 160px;
            height: 160px;
            position: relative;
        }}

        .pie-legend {{
            flex: 1;
        }}

        .pie-legend-item {{
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 12px;
        }}

        .pie-legend-color {{
            width: 16px;
            height: 16px;
            border-radius: 4px;
        }}

        .pie-legend-text {{
            flex: 1;
            color: #374151;
        }}

        .pie-legend-value {{
            font-weight: 600;
            color: #1f2937;
        }}

        /* 字段分布图 */
        .field-distribution {{
            display: flex;
            gap: 8px;
            height: 200px;
            align-items: flex-end;
        }}

        .field-bar-container {{
            flex: 1;
            display: flex;
            flex-direction: column;
            align-items: center;
            height: 100%;
        }}

        .field-bar-wrapper {{
            flex: 1;
            width: 100%;
            display: flex;
            flex-direction: column;
            justify-content: flex-end;
            align-items: center;
        }}

        .field-bar {{
            width: 60%;
            border-radius: 6px 6px 0 0;
            transition: height 0.3s ease;
        }}

        .field-bar-label {{
            margin-top: 8px;
            font-size: 12px;
            color: #6b7280;
            text-align: center;
        }}

        .field-bar-value {{
            font-size: 12px;
            font-weight: 600;
            color: #1f2937;
            margin-bottom: 4px;
        }}

        /* 风险仪表盘 */
        .gauge-container {{
            display: flex;
            justify-content: space-around;
            margin-top: 20px;
        }}

        .gauge {{
            text-align: center;
        }}

        .gauge-circle {{
            width: 100px;
            height: 100px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            margin: 0 auto 10px;
            position: relative;
        }}

        .gauge-value {{
            font-size: 24px;
            font-weight: 700;
            color: white;
        }}

        .gauge-label {{
            font-size: 13px;
            color: #6b7280;
        }}

        /* Tab 样式 */
        .tabs {{
            display: flex;
            gap: 8px;
            margin-bottom: 16px;
            border-bottom: 2px solid #e5e7eb;
            padding-bottom: 8px;
        }}

        .tab {{
            padding: 8px 16px;
            border-radius: 8px 8px 0 0;
            cursor: pointer;
            font-size: 14px;
            font-weight: 500;
            color: #6b7280;
            background: #f3f4f6;
            border: none;
            transition: all 0.2s;
        }}

        .tab:hover {{
            background: #e5e7eb;
        }}

        .tab.active {{
            background: #4f46e5;
            color: white;
        }}

        .tab-content {{
            display: none;
        }}

        .tab-content.active {{
            display: block;
        }}

        /* 滚动条美化 */
        ::-webkit-scrollbar {{
            width: 8px;
        }}

        ::-webkit-scrollbar-track {{
            background: #f1f1f1;
            border-radius: 4px;
        }}

        ::-webkit-scrollbar-thumb {{
            background: #c1c1c1;
            border-radius: 4px;
        }}

        ::-webkit-scrollbar-thumb:hover {{
            background: #a1a1a1;
        }}
    </style>
</head>
<body>
    <div class="container">
        <!-- 头部 -->
        <div class="header">
            <h1>{self.config.title}</h1>
            <div class="meta">生成时间: {timestamp}</div>
        </div>

        <!-- 统计卡片 -->
        <div class="stats-grid">
            <div class="stat-card">
                <div class="label">总结算记录</div>
                <div class="value">{self.stats.get('total_records', 0)}</div>
            </div>
            <div class="stat-card">
                <div class="label">拒付记录</div>
                <div class="value denial">{self.stats.get('denial_records', 0)}</div>
            </div>
            <div class="stat-card">
                <div class="label">基础拒付率</div>
                <div class="value rate">{self.stats.get('denial_rate', 0):.1%}</div>
            </div>
            <div class="stat-card">
                <div class="label">发现规则总数</div>
                <div class="value">{self.stats.get('total_rules', 0)}</div>
            </div>
            <div class="stat-card">
                <div class="label">高风险规则</div>
                <div class="value denial">{self.stats.get('high_risk_count', 0)}</div>
            </div>
            <div class="stat-card">
                <div class="label">平均置信度</div>
                <div class="value">{self.stats.get('avg_confidence', 0):.1%}</div>
            </div>
        </div>

        <!-- 仪表盘区域 -->
        <div class="dashboard-grid">
            <!-- 风险分布仪表盘 -->
            <div class="card">
                <h2>风险等级分布</h2>
                <div class="dashboard-pie">
                    <div class="pie-chart">
                        <svg viewBox="0 0 100 100" style="transform: rotate(-90deg);">
                            <circle cx="50" cy="50" r="40" fill="none" stroke="#fee2e2" stroke-width="20"/>
                            <circle cx="50" cy="50" r="40" fill="none" stroke="#dc2626" stroke-width="20"
                                stroke-dasharray="{self.stats.get('high_risk_count', 0) * 251.2 / max(self.stats.get('total_rules', 1), 1)} {251.2}"
                                style="stroke-dashoffset: 0;"/>
                            <circle cx="50" cy="50" r="40" fill="none" stroke="#f59e0b" stroke-width="20"
                                stroke-dasharray="{self.stats.get('medium_risk_count', 0) * 251.2 / max(self.stats.get('total_rules', 1), 1)} {251.2}"
                                style="stroke-dashoffset: -{self.stats.get('high_risk_count', 0) * 251.2 / max(self.stats.get('total_rules', 1), 1)};"/>
                            <circle cx="50" cy="50" r="40" fill="none" stroke="#22c55e" stroke-width="20"
                                stroke-dasharray="{self.stats.get('low_risk_count', 0) * 251.2 / max(self.stats.get('total_rules', 1), 1)} {251.2}"
                                style="stroke-dashoffset: -{(self.stats.get('high_risk_count', 0) + self.stats.get('medium_risk_count', 0)) * 251.2 / max(self.stats.get('total_rules', 1), 1)};"/>
                        </svg>
                    </div>
                    <div class="pie-legend">
                        <div class="pie-legend-item">
                            <div class="pie-legend-color" style="background: #dc2626;"></div>
                            <div class="pie-legend-text">高风险</div>
                            <div class="pie-legend-value">{self.stats.get('high_risk_count', 0)} 条</div>
                        </div>
                        <div class="pie-legend-item">
                            <div class="pie-legend-color" style="background: #f59e0b;"></div>
                            <div class="pie-legend-text">中风险</div>
                            <div class="pie-legend-value">{self.stats.get('medium_risk_count', 0)} 条</div>
                        </div>
                        <div class="pie-legend-item">
                            <div class="pie-legend-color" style="background: #22c55e;"></div>
                            <div class="pie-legend-text">低风险</div>
                            <div class="pie-legend-value">{self.stats.get('low_risk_count', 0)} 条</div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- 字段类型分布 -->
            <div class="card">
                <h2>字段类型分布</h2>
                <div class="field-distribution">
                    {self._generate_field_distribution()}
                </div>
            </div>
        </div>

        <!-- 规则网络图 & 热力图 -->
        <div class="dashboard-grid">
            <!-- 规则网络图 -->
            <div class="card">
                <h2>规则关联网络图</h2>
                <div class="tabs">
                    <button class="tab active" onclick="showTab('network')">网络图</button>
                    <button class="tab" onclick="showTab('heatmap')">风险热力图</button>
                </div>
                <div id="tab-network" class="tab-content active">
                    <div class="network-container">
                        <svg id="network-graph" viewBox="0 0 600 400">
                            {self._generate_network_svg()}
                        </svg>
                    </div>
                    <div class="network-legend">
                        <div class="legend-item">
                            <div class="legend-dot" style="background: #4f46e5;"></div>
                            <span>诊断 (DIA)</span>
                        </div>
                        <div class="legend-item">
                            <div class="legend-dot" style="background: #0891b2;"></div>
                            <span>手术 (SUR)</span>
                        </div>
                        <div class="legend-item">
                            <div class="legend-dot" style="background: #f59e0b;"></div>
                            <span>计费 (BIL)</span>
                        </div>
                        <div class="legend-item">
                            <div class="legend-dot" style="background: #22c55e;"></div>
                            <span>科室 (DEPT)</span>
                        </div>
                        <div class="legend-item">
                            <div class="legend-dot" style="background: #ec4899;"></div>
                            <span>医保 (INS)</span>
                        </div>
                    </div>
                </div>
                <div id="tab-heatmap" class="tab-content">
                    <table class="heatmap-table">
                        <thead>
                            <tr>
                                <th>字段类型</th>
                                <th>高风险</th>
                                <th>中风险</th>
                                <th>低风险</th>
                                <th>合计</th>
                            </tr>
                        </thead>
                        <tbody>
                            {self._generate_heatmap_rows()}
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- 高风险规则列表 -->
            <div class="card">
                <h2>高风险规则 TOP 10</h2>
                <div class="rules-list">
                    {self._generate_rules_list()}
                </div>
            </div>
        </div>
    </div>

    <script>
        function showTab(tabName) {{
            // 隐藏所有 tab content
            document.querySelectorAll('.tab-content').forEach(el => el.classList.remove('active'));
            document.querySelectorAll('.tab').forEach(el => el.classList.remove('active'));

            // 显示选中的 tab
            document.getElementById('tab-' + tabName).classList.add('active');
            event.target.classList.add('active');
        }}

        // 简单的交互效果
        document.querySelectorAll('.rule-item').forEach(item => {{
            item.addEventListener('mouseenter', function() {{
                this.style.transform = 'translateX(4px)';
                this.style.transition = 'transform 0.2s';
            }});
            item.addEventListener('mouseleave', function() {{
                this.style.transform = 'translateX(0)';
            }});
        }});
    </script>
</body>
</html>"""

        return html

    def _generate_field_distribution(self) -> str:
        """生成字段分布柱状图"""
        distribution = self.stats.get("field_type_distribution", {})
        total = sum(distribution.values()) if distribution else 1

        colors = {
            "DIA": "#4f46e5",
            "SUR": "#0891b2",
            "BIL": "#f59e0b",
            "DEPT": "#22c55e",
            "INS": "#ec4899",
        }

        html_parts = []
        for field_type, label in self.FIELD_PREFIX_MAP.items():
            prefix = field_type.rstrip("_")
            count = distribution.get(prefix, 0)
            percentage = (count / total * 100) if total > 0 else 0
            color = colors.get(prefix, "#6b7280")
            height = max(percentage, 5)  # 最小高度5%

            html_parts.append(f"""
                <div class="field-bar-container">
                    <div class="field-bar-wrapper">
                        <div class="field-bar-value">{count}</div>
                        <div class="field-bar" style="height: {height}%; background: {color};"></div>
                    </div>
                    <div class="field-bar-label">{label}</div>
                </div>
            """)

        return "".join(html_parts)

    def _generate_network_svg(self) -> str:
        """生成网络图SVG"""
        if not self.network_nodes:
            return '<text x="300" y="200" text-anchor="middle" fill="#6b7280">暂无网络数据</text>'

        # 为节点计算位置（简单的圆形布局）
        nodes = self.network_nodes
        n = len(nodes)
        center_x, center_y = 300, 200
        radius = 150

        # 颜色映射
        colors = {
            "DIA": "#4f46e5",
            "SUR": "#0891b2",
            "BIL": "#f59e0b",
            "DEPT": "#22c55e",
            "INS": "#ec4899",
        }

        # 为每个节点分配位置
        for i, node in enumerate(nodes):
            if n == 1:
                angle = 0
            else:
                angle = 2 * 3.14159 * i / n
            node["x"] = center_x + radius * (0.3 + 0.7 * (i % 2 == 0 and 1 or 0.7)) * (1 if i % 4 < 2 else -1 if i % 4 >= 2 else 0) * abs(1 - (i % 3) * 0.3)
            node["y"] = center_y + radius * 0.8 * (1 if i % 2 == 0 else -1 if i % 2 == 1 else 0) * (1 - (i % 2) * 0.4)

        # 简单手工布局
        for i, node in enumerate(nodes):
            angle = 2 * 3.14159 * i / n - 3.14159 / 2
            spread = 0.6 + 0.4 * (i % 3) / 2
            node["x"] = center_x + radius * spread * (1 if i % 2 == 0 else -1) * (0.5 + (i % 3) * 0.2)
            node["y"] = center_y + radius * spread * (1 if (i // 2) % 2 == 0 else -1) * (0.5 + ((i + 1) % 3) * 0.2)

        svg_parts = []

        # 绘制边
        for edge in self.network_edges:
            source = next((n for n in nodes if n["id"] == edge["source"]), None)
            target = next((n for n in nodes if n["id"] == edge["target"]), None)
            if source and target:
                opacity = 0.3 + edge["weight"] * 0.5
                svg_parts.append(
                    f'<line x1="{source["x"]:.0f}" y1="{source["y"]:.0f}" '
                    f'x2="{target["x"]:.0f}" y2="{target["y"]:.0f}" '
                    f'stroke="#9ca3af" stroke-width="{1 + edge["weight"] * 2}" '
                    f'stroke-opacity="{opacity}"/>'
                )

        # 绘制节点
        for node in nodes:
            color = colors.get(node["type"], "#6b7280")
            # 节点大小基于风险得分
            size = 8 + node["risk_score"] * 2
            svg_parts.append(
                f'<circle cx="{node["x"]:.0f}" cy="{node["y"]:.0f}" r="{size}" '
                f'fill="{color}" opacity="0.85"/>'
            )
            # 添加标签
            label_y = node["y"] - size - 5
            if label_y < 20:
                label_y = node["y"] + size + 15
            svg_parts.append(
                f'<text x="{node["x"]:.0f}" y="{label_y:.0f}" '
                f'text-anchor="middle" font-size="10" fill="#374151">'
                f'{node["label"][:12]}</text>'
            )

        return "".join(svg_parts) if svg_parts else '<text x="300" y="200" text-anchor="middle" fill="#6b7280">暂无网络数据</text>'

    def _generate_heatmap_rows(self) -> str:
        """生成热力图表格行"""
        html_parts = []
        for row in self.heatmap_data.get("matrix", []):
            high = row.get("high_risk", 0)
            medium = row.get("medium_risk", 0)
            low = row.get("low_risk", 0)
            total = row.get("total", 0)

            html_parts.append(f"""
                <tr>
                    <td>{row.get("type", "")}</td>
                    <td><div class="heatmap-cell {'high' if high > 0 else ''}" style="opacity: {0.3 + high * 0.3 if high > 0 else 0.3}">{high}</div></td>
                    <td><div class="heatmap-cell {'medium' if medium > 0 else ''}" style="opacity: {0.3 + medium * 0.3 if medium > 0 else 0.3}">{medium}</div></td>
                    <td><div class="heatmap-cell {'low' if low > 0 else ''}" style="opacity: {0.3 + low * 0.3 if low > 0 else 0.3}">{low}</div></td>
                    <td><strong>{total}</strong></td>
                </tr>
            """)

        return "".join(html_parts) if html_parts else "<tr><td colspan='5'>暂无热力图数据</td></tr>"

    def _generate_rules_list(self) -> str:
        """生成高风险规则列表"""
        # 按风险等级和置信度排序
        sorted_rules = sorted(
            self.mining_rules,
            key=lambda r: (
                0 if r.risk_level == RiskLevel.HIGH else 1 if r.risk_level == RiskLevel.MEDIUM else 2,
                -r.confidence
            )
        )[:10]

        if not sorted_rules:
            return '<div class="rule-item" style="background:#f9fafb;border-color:#e5e7eb;">暂无高风险规则</div>'

        html_parts = []
        for rule in sorted_rules:
            risk_class = "high" if rule.risk_level == RiskLevel.HIGH else "medium" if rule.risk_level == RiskLevel.MEDIUM else "low"
            risk_label = "高风险" if rule.risk_level == RiskLevel.HIGH else "中风险" if rule.risk_level == RiskLevel.MEDIUM else "低风险"

            # 格式化条件
            conditions = " + ".join([
                self._field_to_display_name(item) for item in rule.antecedent
            ])

            html_parts.append(f"""
                <div class="rule-item {risk_class}">
                    <div class="rule-header">
                        <span class="rule-id">{rule.rule_id}</span>
                        <span class="risk-badge {risk_class}">{risk_label}</span>
                    </div>
                    <div class="rule-desc">{conditions}</div>
                    <div class="rule-metrics">
                        <span class="rule-metric">置信度: <strong>{rule.confidence:.1%}</strong></span>
                        <span class="rule-metric">提升度: <strong>{rule.lift:.2f}x</strong></span>
                        <span class="rule-metric">支持度: <strong>{rule.support:.2%}</strong></span>
                    </div>
                    <div class="rule-suggestion">💡 {rule.suggestion}</div>
                </div>
            """)

        return "".join(html_parts)

    def export_html(self, filepath: str) -> None:
        """
        导出HTML报告到文件

        Args:
            filepath: 输出文件路径
        """
        html = self.generate_html_report()

        # 确保目录存在
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(html)

        print(f"HTML报告已导出到: {filepath}")

    def get_network_json(self) -> Dict[str, Any]:
        """获取网络图JSON数据（用于JavaScript渲染）"""
        return {
            "nodes": self.network_nodes,
            "edges": self.network_edges,
        }

    def get_stats_json(self) -> Dict[str, Any]:
        """获取统计数据JSON"""
        return self.stats


def generate_visual_report(
    report: RuleReport,
    mining_rules: List[MiningRule],
    causal_rules: List[CausalRule],
    cutset_rules: List[MinimalCutSet],
    records: List[ClaimRecord],
    output_path: str = "outputs/visual_report.html",
) -> str:
    """
    便捷函数：生成可视化报告

    Args:
        report: 规则说明书
        mining_rules: 挖掘出的关联规则
        causal_rules: 因果规则
        cutset_rules: 最小割集规则
        records: 结算记录
        output_path: 输出路径

    Returns:
        HTML报告内容
    """
    visualizer = HTMLVisualizer()
    visualizer.set_data(report, mining_rules, causal_rules, cutset_rules, records)
    visualizer.export_html(output_path)
    return visualizer.generate_html_report()


if __name__ == "__main__":
    # 测试代码
    from data_loader import DataLoader
    from preprocessor import DataPreprocessor
    from pattern_miner import PatternMiner
    from causal_inferrer import CausalInferrer
    from minimal_cutset import MinimalCutsetFinder
    from rule_report_generator import generate_rule_report
    from pathlib import Path

    data_dir = Path(__file__).parent.parent / "data"
    csv_file = data_dir / "sample_claims.csv"
    output_dir = Path(__file__).parent.parent / "outputs"
    output_dir.mkdir(exist_ok=True)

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
        mining_rules = miner.get_mining_rules(top_n=50)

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

        # 生成规则说明书
        print("\n生成规则说明书...")
        rule_report = generate_rule_report(
            records=processed,
            mining_rules=mining_rules,
            causal_rules=causal_rules,
            cutset_rules=cutset_rules,
        )

        # 生成可视化报告
        print("\n生成可视化报告...")
        output_path = output_dir / "visual_report.html"
        generate_visual_report(
            report=rule_report,
            mining_rules=mining_rules,
            causal_rules=causal_rules,
            cutset_rules=cutset_rules,
            records=processed,
            output_path=str(output_path),
        )

        print(f"\n可视化报告已生成: {output_path}")
    else:
        print(f"示例数据文件不存在: {csv_file}")