# 医保风控规则反向推断与自检台

## 项目概述

基于医院历史医保拒付案例库，用规则挖掘与因果推断技术反向推断医保风控规则，生成可读的「医保风控规则说明书」和「合规自检清单」，帮助医保办和医务科提前发现高风险结算项。

**核心价值**：从真实拒付数据中反向「还原」医保风控逻辑，把黑盒规则变成可读、可查、可自检的白盒清单。

## 核心功能

- **规则挖掘引擎**：从历史拒付数据中挖掘高频拒付模式（Apriori 关联规则）
- **因果规则推断**：识别必要拒付条件（必定导致拒付）和充分拒付条件（单独即可导致拒付）
- **最小割集分析**：找出导致拒付的最小字段组合，区分核心规则与边缘规则
- **规则说明书生成**：将复杂规则转换为可读的自然语言描述，支持 CLI 表格输出和 JSON 导出
- **LLM规则解释**：AI 驱动的规则归因与逻辑说明（支持 OpenAI / Ollama / 本地降级）
- **合规自检清单**：对新的结算数据进行风险评估，生成提交前整改建议
- **HTML可视化报告**：规则网络图、风险热力图、规则分类仪表盘

## 技术栈

- **Python**：数据处理、规则引擎、因果推断、LLM 集成
- **TypeScript/Node.js**：CLI 交互界面（彩色输出、交互式菜单）

## 安装

### Python 环境

```bash
# 克隆项目后，进入项目目录
cd medicare-risk-rule-infer

# 安装 Python 依赖
pip install -r requirements.txt

# 或使用 pip 安装为可执行命令（无需每次指定 -m src.cli）
pip install -e .
# 安装后即可直接使用：medicare-risk-infer mine -i data/sample_claims.csv
```

> **注意**：`requirements.txt` 中的 `pandas`、`openpyxl` 为可选依赖（仅在使用 Excel 文件时需要）。核心功能仅依赖 Python 标准库。

### Node.js 环境（可选，用于增强 CLI 体验）

```bash
npm install
```

安装后可通过 `npx ts-node bin/cli.ts` 或 `npm run cli` 使用 TypeScript 编写的增强交互界面。

### 环境变量（可选）

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 填入您的配置
# OPENAI_API_KEY=sk-your-api-key-here
# OPENAI_MODEL=gpt-4o-mini
# LOCAL_LLM_URL=http://localhost:11434/v1/chat/completions
```

- 若不设置 `OPENAI_API_KEY`，LLM 解释模块会自动降级为本地规则映射解释（不调用外部 API）

## 使用方法

### 命令行界面（推荐）

```bash
# 规则挖掘 - 从历史数据中挖掘拒付关联规则
python -m src.cli mine -i data/sample_claims.csv -o data/mined_rules.json

# 因果推断 - 推断必要条件与充分条件
python -m src.cli infer -i data/sample_claims.csv -o data/causal_rules.json

# 生成规则说明书（完整报告）
python -m src.cli report -i data/sample_claims.csv -o outputs/rule_report.json

# 合规自检 - 对新结算数据进行风险评估
python -m src.cli check -i data/sample_claims.csv -o outputs/compliance_report.json

# HTML可视化报告 - 生成可在浏览器中打开的交互报告
python -m src.cli serve -i data/sample_claims.csv -o outputs/visual_report.html --open
```

### 子命令详解

#### `mine` — 规则挖掘

```
python -m src.cli mine -i <输入CSV> -o <输出JSON> [选项]
```

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-i, --input` | 输入结算记录 CSV 文件路径 | `data/sample_claims.csv` |
| `-o, --output` | 输出关联规则 JSON 文件路径 | `data/mined_rules.json` |
| `--min-support` | 最小支持度（0.0~1.0），低于此值的项集被过滤 | `0.05` |
| `--min-confidence` | 最小置信度（0.0~1.0），低于此值的规则被过滤 | `0.5` |
| `--top-n` | 最多输出前 N 条规则 | `50` |

**输出格式**（JSON）：
```json
{
  "rules": [
    {
      "id": "MRR-001",
      "antecedent": ["诊断编码=I10"],
      "consequent": ["拒付=true"],
      "support": 0.15,
      "confidence": 0.72,
      "lift": 2.1,
      "risk_level": "high"
    }
  ]
}
```

#### `infer` — 因果推断

```
python -m src.cli infer -i <输入CSV> -o <输出JSON> [选项]
```

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-i, --input` | 输入结算记录 CSV 文件路径 | `data/sample_claims.csv` |
| `-o, --output` | 输出因果规则 JSON 文件路径 | `data/causal_rules.json` |
| `--min-necessary-score` | 必要条件最小因果得分 | `0.5` |
| `--min-sufficient-score` | 充分条件最小因果得分 | `0.3` |
| `--top-n` | 最多输出前 N 条规则 | `50` |

**输出格式**（JSON）：
```json
{
  "causal_rules": [
    {
      "id": "CR-001",
      "condition_type": "necessary",
      "condition": "手术操作包含=MCC",
      "causal_score": 0.82,
      "description": "当手术操作包含MCC时，为必要拒付条件"
    }
  ]
}
```

#### `report` — 规则说明书

```
python -m src.cli report -i <输入CSV> -o <输出JSON> [选项]
```

生成包含关联规则、因果规则、最小割集规则的完整说明书，同时在终端打印高/中/低风险规则摘要。

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-i, --input` | 输入结算记录 CSV 文件路径 | `data/sample_claims.csv` |
| `-o, --output` | 输出规则说明书 JSON 路径 | `outputs/rule_report.json` |
| `--min-support` | 最小支持度 | `0.05` |
| `--min-confidence` | 最小置信度 | `0.5` |
| `--top-n` | 每类规则最多输出前 N 条 | `50` |

#### `check` — 合规自检

```
python -m src.cli check -i <输入CSV> -o <输出JSON> [选项]
```

对新的结算记录进行合规自检，输出每条记录的风险评分、高风险字段和整改建议。

> **前提**：需先运行 `mine` 和 `infer` 生成规则文件（`data/mined_rules.json` 和 `data/causal_rules.json`）

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-i, --input` | 待检查结算记录 CSV 文件路径 | `data/sample_claims.csv` |
| `-o, --output` | 输出合规自检报告 JSON 路径 | `outputs/compliance_report.json` |
| `-p, --pattern-rules` | 关联规则文件路径 | `data/mined_rules.json` |
| `-c, --causal-rules` | 因果规则文件路径 | `data/causal_rules.json` |

**输出格式**（JSON）：
```json
{
  "total_records": 100,
  "high_risk_count": 12,
  "medium_risk_count": 35,
  "low_risk_count": 53,
  "records": [
    {
      "case_id": "CLM-001",
      "risk_level": "high",
      "risk_score": 0.85,
      "high_risk_fields": ["手术操作=MCC", "诊断编码=I10"],
      "suggestions": ["建议复核手术操作合理性", "检查诊断与手术匹配性"]
    }
  ]
}
```

#### `serve` — HTML 可视化报告

```
python -m src.cli serve -i <输入CSV> -o <输出HTML> [选项]
```

生成可在浏览器中打开的交互式 HTML 报告，包含规则网络图、风险热力图和规则分类仪表盘。

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-i, --input` | 输入结算记录 CSV 文件路径 | `data/sample_claims.csv` |
| `-o, --output` | 输出 HTML 文件路径 | `outputs/visual_report.html` |
| `--open` | 生成后自动在浏览器中打开 | `false` |

### 全局参数

| 参数 | 说明 |
|------|------|
| `-v, --verbose` | 显示详细日志（DEBUG 级别） |
| `-q, --quiet` | 静默模式，只输出结果，不打印摘要 |

### TypeScript CLI 增强界面（可选）

```bash
# 使用 Node.js 交互式菜单
npx ts-node bin/cli.ts

# 或通过 npm script
npm run cli
```

提供彩色输出、交互式菜单和进度条，适合在终端中手动探索使用。

## 输出格式说明

### 终端输出

所有子命令在非静默模式下均会在终端打印摘要表格，格式示例：

```
=== 规则挖掘摘要 ===
总记录数: 100
频繁项集: 23
关联规则: 47
高风险规则: 8
中风险规则: 15
低风险规则: 24
```

### JSON 文件输出

各子命令均支持 JSON 格式导出，便于后续分析或与院内系统对接。JSON 文件结构请参见上方各子命令说明。

### HTML 报告

`serve` 命令生成的 HTML 报告包含：

- **规则网络图**：展示字段间的关联关系（SVG 绘制，无需网络）
- **风险热力图**：展示高风险字段在各类别中的分布
- **规则分类仪表盘**：按高/中/低风险分类展示规则列表
- **拒付率趋势**：基础拒付率与各类规则覆盖情况

## 项目结构

```
medicare-risk-rule-infer/
├── src/                          # Python 核心代码
│   ├── __init__.py
│   ├── data_models.py            # 数据模型（ClaimRecord, DenialFlag 等）
│   ├── data_loader.py            # CSV/Excel 数据加载器
│   ├── preprocessor.py           # 数据预处理（归一化、空值处理）
│   ├── pattern_miner.py         # 频繁项集 + 关联规则挖掘（Apriori）
│   ├── causal_inferrer.py        # 因果规则推断（必要/充分条件）
│   ├── minimal_cutset.py         # 最小割集分析（Quine-McCluskey）
│   ├── rule_report_generator.py  # 规则说明书生成（自然语言转换）
│   ├── llm_explainer.py          # LLM 规则解释（支持 OpenAI/Ollama）
│   ├── compliance_checker.py     # 合规自检引擎
│   ├── visualizer.py             # HTML 可视化报告生成
│   └── cli.py                    # Python CLI 入口
├── bin/
│   └── cli.ts                    # TypeScript CLI 交互界面
├── data/
│   ├── sample_claims.csv         # 示例结算数据（100条）
│   └── denial_reasons.json       # 拒付原因代码对照表
├── tests/                        # 单元测试
│   ├── test_pattern_miner.py
│   ├── test_causal_inferrer.py
│   ├── test_minimal_cutset.py
│   └── test_end_to_end.py
├── outputs/                     # 输出目录（运行自动创建）
├── .env.example                  # 环境变量模板
├── .gitignore
├── pyproject.toml               # Python 包配置
├── package.json                 # Node.js 依赖
├── tsconfig.json                # TypeScript 配置
├── requirements.txt             # Python 依赖
└── README.md
```

## CSV 数据格式

输入 CSV 文件应包含以下字段（`sample_claims.csv` 为示例）：

| 字段名 | 类型 | 说明 | 示例 |
|--------|------|------|------|
| `case_id` | string | 病例唯一标识 | `CLM-001` |
| `icd_code` | string | 主诊断 ICD 编码 | `I10` |
| `surgery_code` | string | 手术操作编码 | `MCC` |
| `billing_items` | string | 计费项目（逗号分隔） | `A001,B002,C003` |
| `amount` | float | 总金额（元） | `12500.00` |
| `quantity` | int | 数量 | `3` |
| `denial_flag` | bool | 是否拒付（0/1） | `1` |
| `denial_reason` | string | 拒付原因代码 | `D001` |

> 详细字段说明请参考 `data/denial_reasons.json` 中的拒付原因代码对照表。

## 适用场景

| 角色 | 场景 | 使用方式 |
|------|------|----------|
| **医保办** | 每月结算审核前自检，提前发现高风险项，减少拒付 | `check` 子命令 |
| **医务科** | 了解哪些诊疗行为最易触发拒付，优化临床路径 | `report` 子命令 |
| **信息科** | 从历史数据中构建规则知识库，支持 HIS/EMR 系统改造 | `mine` + `infer` 子命令 |
| **质控办** | 分析拒付原因分布，完善质控规则与事前提醒 | `report` + `serve` 子命令 |

## 常见问题

**Q: 运行 `check` 时提示规则文件不存在？**
> 需要先运行 `mine` 和 `infer` 子命令生成规则文件：
> ```bash
> python -m src.cli mine -i data/sample_claims.csv
> python -m src.cli infer -i data/sample_claims.csv
> ```

**Q: 规则数量为 0 或很少？**
> 尝试降低 `--min-support` 和 `--min-confidence` 参数（如 `--min-support 0.01 --min-confidence 0.3`）。样本量较小时需降低阈值。

**Q: LLM 解释功能无法使用？**
> 检查是否设置了 `OPENAI_API_KEY` 环境变量，或配置 `LOCAL_LLM_URL` 使用 Ollama 本地模型。若均未配置，模块会自动降级为本地规则映射解释。

**Q: 如何处理 Excel 格式的数据？**
> 安装 `pandas` 和 `openpyxl`（`pip install pandas openpyxl`），数据加载器会自动识别 `.xlsx`/`.xls` 文件。

**Q: 样本数据量较少，规则挖掘效果不佳？**
> 建议准备至少 200 条以上历史结算记录（包含足够的拒付案例），以获得更可靠的规则挖掘结果。

## 数据隐私声明

本工具仅在本地处理数据，不会上传任何结算记录至外部服务器。LLM 解释功能（如启用）仅将字段名称和规则描述发送至 API，不包含原始病例详情。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
