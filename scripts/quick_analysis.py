#!/usr/bin/env python
"""
医保风控规则反向推断与自检台 - 快速分析脚本
无需运行完整pipeline，直接分析sample_claims.csv数据
"""

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple


def load_data(csv_path: str) -> List[Dict]:
    """加载CSV数据"""
    with open(csv_path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def analyze_denial_rate(records: List[Dict]) -> Dict:
    """分析拒付率"""
    total = len(records)
    denied = sum(1 for r in records if r["denial_flag"] == "1")
    return {
        "total": total,
        "denied": denied,
        "normal": total - denied,
        "denial_rate": denied / total * 100 if total > 0 else 0,
    }


def analyze_by_department(records: List[Dict]) -> Dict:
    """按科室分析拒付情况"""
    stats = defaultdict(lambda: {"total": 0, "denied": 0, "amount": 0.0})
    for r in records:
        dept = r["department"]
        stats[dept]["total"] += 1
        stats[dept]["denied"] += 1 if r["denial_flag"] == "1" else 0
        stats[dept]["amount"] += float(r["total_amount"])

    result = {}
    for dept, s in stats.items():
        result[dept] = {
            "total": s["total"],
            "denied": s["denied"],
            "denial_rate": s["denied"] / s["total"] * 100 if s["total"] > 0 else 0,
            "avg_amount": s["amount"] / s["total"] if s["total"] > 0 else 0,
        }
    return result


def analyze_by_insurance_type(records: List[Dict]) -> Dict:
    """按医保类型分析"""
    stats = defaultdict(lambda: {"total": 0, "denied": 0})
    for r in records:
        ins = r["insurance_type"]
        stats[ins]["total"] += 1
        stats[ins]["denied"] += 1 if r["denial_flag"] == "1" else 0

    result = {}
    for ins, s in stats.items():
        result[ins] = {
            "total": s["total"],
            "denied": s["denied"],
            "denial_rate": s["denied"] / s["total"] * 100 if s["total"] > 0 else 0,
        }
    return result


def analyze_denial_reasons(records: List[Dict]) -> Dict:
    """分析拒付原因分布"""
    reasons = defaultdict(int)
    for r in records:
        if r["denial_flag"] == "1":
            # 解析拒付原因列表
            codes_str = r["denial_reason_codes"]
            if codes_str and codes_str != "[]":
                codes = codes_str.strip("[]").replace("'", "").split(", ")
                for code in codes:
                    if code:
                        reasons[code.strip()] += 1
    return dict(sorted(reasons.items(), key=lambda x: -x[1]))


def analyze_diagnosis_patterns(records: List[Dict]) -> Dict:
    """分析诊断编码与拒付关系"""
    patterns = defaultdict(lambda: {"total": 0, "denied": 0})
    for r in records:
        diag = r["diagnosis_codes"]
        patterns[diag]["total"] += 1
        patterns[diag]["denied"] += 1 if r["denial_flag"] == "1" else 0

    result = {}
    for diag, s in patterns.items():
        if s["total"] >= 3:  # 只显示样本数>=3的
            result[diag] = {
                "total": s["total"],
                "denied": s["denied"],
                "denial_rate": s["denied"] / s["total"] * 100,
            }
    return result


def analyze_amount_distribution(records: List[Dict]) -> Dict:
    """分析金额分布"""
    amounts = [float(r["total_amount"]) for r in records]
    denied_amounts = [float(r["total_amount"]) for r in records if r["denial_flag"] == "1"]
    normal_amounts = [float(r["total_amount"]) for r in records if r["denial_flag"] == "0"]

    return {
        "all": {"min": min(amounts), "max": max(amounts), "avg": sum(amounts) / len(amounts)},
        "denied": {"min": min(denied_amounts), "max": max(denied_amounts), "avg": sum(denied_amounts) / len(denied_amounts)} if denied_amounts else {},
        "normal": {"min": min(normal_amounts), "max": max(normal_amounts), "avg": sum(normal_amounts) / len(normal_amounts)} if normal_amounts else {},
    }


def analyze_high_risk_cases(records: List[Dict], top_n: int = 10) -> List[Dict]:
    """识别高风险案例（高金额+拒付）"""
    denied = [r for r in records if r["denial_flag"] == "1"]
    sorted_denied = sorted(denied, key=lambda x: float(x["total_amount"]), reverse=True)
    return sorted_denied[:top_n]


def print_report(records: List[Dict]):
    """打印分析报告"""
    print("=" * 60)
    print("  医保风控规则反向推断 - 快速数据分析报告")
    print("=" * 60)
    print()

    # 1. 总体拒付率
    rate_info = analyze_denial_rate(records)
    print(f"【1. 总体拒付率】")
    print(f"  总记录数: {rate_info['total']}")
    print(f"  拒付记录: {rate_info['denied']} ({rate_info['denial_rate']:.1f}%)")
    print(f"  正常记录: {rate_info['normal']} ({100-rate_info['denial_rate']:.1f}%)")
    print()

    # 2. 按科室分析
    dept_info = analyze_by_department(records)
    print(f"【2. 科室拒付分析】")
    print(f"  {'科室':<10} {'总数':>6} {'拒付':>6} {'拒付率':>8} {'均金额':>10}")
    print(f"  {'-'*10} {'-'*6} {'-'*6} {'-'*8} {'-'*10}")
    for dept in sorted(dept_info.keys(), key=lambda x: -dept_info[x]["denial_rate"]):
        d = dept_info[dept]
        print(f"  {dept:<10} {d['total']:>6} {d['denied']:>6} {d['denial_rate']:>7.1f}% {d['avg_amount']:>10.2f}")
    print()

    # 3. 按医保类型分析
    ins_info = analyze_by_insurance_type(records)
    print(f"【3. 医保类型拒付分析】")
    for ins, d in ins_info.items():
        print(f"  {ins}: {d['denied']}/{d['total']} ({d['denial_rate']:.1f}%)")
    print()

    # 4. 拒付原因分布
    reason_info = analyze_denial_reasons(records)
    print(f"【4. 拒付原因分布】(Top 10)")
    # 加载拒付原因描述
    reason_desc = {
        "D001": "诊断与手术不匹配",
        "D002": "计费与诊断不相关",
        "D003": "药品用量超范围",
        "D004": "项目重复计费",
        "D005": "手术与主诊断不符",
        "D006": "限制性药品无依据",
        "D007": "检查项目过度组合",
        "D008": "住院天数超范围",
        "D009": "中医适宜技术滥用",
        "D010": "耗材重复计费",
        "D011": "诊断编码选择错误",
        "D012": "手术等级不匹配",
        "D013": "药品适应症不符",
        "D014": "未完成必要项目",
        "D015": "会诊记录缺失",
    }
    for i, (code, count) in enumerate(reason_info.items(), 1):
        desc = reason_desc.get(code, "未知原因")
        print(f"  {i:2}. {code}: {count}次 ({desc})")
        if i >= 10:
            break
    print()

    # 5. 金额分布
    amount_info = analyze_amount_distribution(records)
    print(f"【5. 金额分布】")
    print(f"  全部记录: 均额 {amount_info['all']['avg']:,.2f} (范围: {amount_info['all']['min']:,.2f} - {amount_info['all']['max']:,.2f})")
    if amount_info.get("denied"):
        print(f"  拒付记录: 均额 {amount_info['denied']['avg']:,.2f} (范围: {amount_info['denied']['min']:,.2f} - {amount_info['denied']['max']:,.2f})")
    if amount_info.get("normal"):
        print(f"  正常记录: 均额 {amount_info['normal']['avg']:,.2f} (范围: {amount_info['normal']['min']:,.2f} - {amount_info['normal']['max']:,.2f})")
    print()

    # 6. 高风险案例
    high_risk = analyze_high_risk_cases(records)
    print(f"【6. 高风险案例】(金额最高拒付记录 Top 10)")
    print(f"  {'ID':<8} {'科室':<10} {'金额':>12} {'拒付原因'}")
    print(f"  {'-'*8} {'-'*10} {'-'*12} {'-'*20}")
    for r in high_risk:
        reasons = r["denial_reason_codes"][1:-1].replace("'", "") if r["denial_reason_codes"] != "[]" else ""
        print(f"  {r['case_id']:<8} {r['department']:<10} {float(r['total_amount']):>12,.2f} {reasons[:40]}")
    print()

    print("=" * 60)
    print("提示: 运行 'bash scripts/demo.sh' 体验完整pipeline")
    print("      或运行 'python -m src.cli serve --open' 查看HTML报告")
    print("=" * 60)


def main():
    """主入口"""
    script_dir = Path(__file__).parent
    project_dir = script_dir.parent
    csv_path = project_dir / "data" / "sample_claims.csv"

    if not csv_path.exists():
        print(f"错误: 数据文件不存在: {csv_path}")
        return 1

    records = load_data(str(csv_path))
    print_report(records)
    return 0


if __name__ == "__main__":
    exit(main())