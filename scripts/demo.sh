#!/bin/bash
# 医保风控规则反向推断与自检台 - 演示脚本
# 快速体验完整流程

set -e

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
DATA_DIR="$PROJECT_DIR/data"
OUTPUTS_DIR="$PROJECT_DIR/outputs"

echo -e "${BLUE}============================================${NC}"
echo -e "${BLUE}  医保风控规则反向推断与自检台 - 演示${NC}"
echo -e "${BLUE}============================================${NC}"
echo ""

# 创建输出目录
mkdir -p "$OUTPUTS_DIR"

# 检查Python环境
if ! command -v python &> /dev/null; then
    echo -e "${RED}错误: 未找到Python环境${NC}"
    exit 1
fi

# 步骤1: 数据概览
echo -e "${GREEN}[步骤 1/5]${NC} 查看数据概览..."
echo "----------------------------------------------"
python -c "
import csv
with open('$DATA_DIR/sample_claims.csv', 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    records = list(reader)
    total = len(records)
    denied = sum(1 for r in records if r['denial_flag'] == '1')
    print(f'总记录数: {total}')
    print(f'拒付记录: {denied} ({denied/total*100:.1f}%)')
    print(f'正常记录: {total-denied} ({(total-denied)/total*100:.1f}%)')

    # 科室分布
    print()
    print('科室分布:')
    depts = {}
    for r in records:
        d = r['department']
        depts[d] = depts.get(d, 0) + 1
    for dept, count in sorted(depts.items(), key=lambda x: -x[1]):
        print(f'  {dept}: {count}条')
"
echo ""

# 步骤2: 规则挖掘
echo -e "${GREEN}[步骤 2/5]${NC} 执行拒付模式挖掘..."
echo "----------------------------------------------"
python -m src.cli mine \
    -i "$DATA_DIR/sample_claims.csv" \
    -o "$DATA_DIR/mined_rules_demo.json" \
    --min-support 0.03 \
    --min-confidence 0.4 \
    --top-n 30 \
    -q
echo -e "${YELLOW}规则已保存到: $DATA_DIR/mined_rules_demo.json${NC}"
echo ""

# 步骤3: 因果推断
echo -e "${GREEN}[步骤 3/5]${NC} 执行因果规则推断..."
echo "----------------------------------------------"
python -m src.cli infer \
    -i "$DATA_DIR/sample_claims.csv" \
    -o "$DATA_DIR/causal_rules_demo.json" \
    --top-n 20 \
    -q
echo -e "${YELLOW}因果规则已保存到: $DATA_DIR/causal_rules_demo.json${NC}"
echo ""

# 步骤4: 生成规则说明书
echo -e "${GREEN}[步骤 4/5]${NC} 生成风控规则说明书..."
echo "----------------------------------------------"
python -m src.cli report \
    -i "$DATA_DIR/sample_claims.csv" \
    -o "$OUTPUTS_DIR/rule_report_demo.json" \
    --top-n 30 \
    -q
echo -e "${YELLOW}规则说明书已保存到: $OUTPUTS_DIR/rule_report_demo.json${NC}"
echo ""

# 步骤5: 合规自检
echo -e "${GREEN}[步骤 5/5]${NC} 执行结算记录合规自检..."
echo "----------------------------------------------"
python -m src.cli check \
    -i "$DATA_DIR/sample_claims.csv" \
    -o "$OUTPUTS_DIR/compliance_report_demo.json" \
    -p "$DATA_DIR/mined_rules_demo.json" \
    -c "$DATA_DIR/causal_rules_demo.json" \
    -q
echo -e "${YELLOW}合规自检报告已保存到: $OUTPUTS_DIR/compliance_report_demo.json${NC}"
echo ""

# 清理临时文件
rm -f "$DATA_DIR/mined_rules_demo.json" "$DATA_DIR/causal_rules_demo.json"

echo -e "${BLUE}============================================${NC}"
echo -e "${GREEN}  演示完成！${NC}"
echo ""
echo "输出文件:"
echo "  - $OUTPUTS_DIR/rule_report_demo.json (规则说明书)"
echo "  - $OUTPUTS_DIR/compliance_report_demo.json (合规自检报告)"
echo ""
echo "下一步建议:"
echo "  1. 查看 outputs/ 目录下的JSON报告"
echo "  2. 运行 'python -m src.cli serve --open' 生成HTML可视化报告"
echo "  3. 使用 'python scripts/quick_analysis.py' 查看快速分析"
echo -e "${BLUE}============================================${NC}"