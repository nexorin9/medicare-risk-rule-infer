# Medicare Risk Rule Reverse Inference and Self-Check Console

## Project Overview

Based on the hospital's historical medical insurance rejection case database, this project uses rule mining and causal inference techniques to reversely infer Medicare risk control rules, generating readable "Medicare Risk Control Rule Documentation" and "Compliance Self-Check Lists" to help the Medical Insurance Office and Medical Affairs Department identify high-risk settlement items in advance.

**Core Value**: Reversely "reconstruct" Medicare risk control logic from real rejection data, transforming black-box rules into readable, searchable, and self-checkable white-box checklists.

## Core Features

- **Rule Mining Engine**: Mine high-frequency rejection patterns from historical rejection data (Apriori association rules)
- **Causal Rule Inference**: Identify necessary rejection conditions (must lead to rejection) and sufficient rejection conditions (can lead to rejection alone)
- **Minimal Cutset Analysis**: Find the minimal field combinations that cause rejection, distinguishing core rules from edge rules
- **Rule Documentation Generation**: Convert complex rules into readable natural language descriptions, supporting CLI table output and JSON export
- **LLM Rule Explanation**: AI-driven rule attribution and logic explanation (supports OpenAI / Ollama / local fallback)
- **Compliance Self-Check List**: Risk assessment for new settlement data, generating pre-submission correction suggestions
- **HTML Visualization Report**: Rule network graphs, risk heatmaps, rule classification dashboards

## Tech Stack

- **Python**: Data processing, rule engine, causal inference, LLM integration
- **TypeScript/Node.js**: CLI interactive interface (colored output, interactive menus)

## Installation

### Python Environment

```bash
# After cloning the project, enter the project directory
cd medicare-risk-rule-infer

# Install Python dependencies
pip install -r requirements.txt

# Or install as an executable command (no need to specify -m src.cli each time)
pip install -e .
# After installation, you can use directly: medicare-risk-infer mine -i data/sample_claims.csv
```

> **Note**: `pandas` and `openpyxl` in `requirements.txt` are optional dependencies (only needed when using Excel files). Core functionality depends only on the Python standard library.

### Node.js Environment (Optional, for enhanced CLI experience)

```bash
npm install
```

After installation, you can use the TypeScript interactive interface via `npx ts-node bin/cli.ts` or `npm run cli`.

### Environment Variables (Optional)

```bash
# Copy environment variable template
cp .env.example .env

# Edit .env to fill in your configuration
# OPENAI_API_KEY=sk-your-api-key-here
# OPENAI_MODEL=gpt-4o-mini
# LOCAL_LLM_URL=http://localhost:11434/v1/chat/completions
```

- If `OPENAI_API_KEY` is not set, the LLM explanation module will automatically fall back to local rule mapping explanation (without calling external API)

## Usage

### Command Line Interface (Recommended)

```bash
# Rule Mining - Mine rejection association rules from historical data
python -m src.cli mine -i data/sample_claims.csv -o data/mined_rules.json

# Causal Inference - Infer necessary and sufficient conditions
python -m src.cli infer -i data/sample_claims.csv -o data/causal_rules.json

# Generate Rule Documentation (Complete Report)
python -m src.cli report -i data/sample_claims.csv -o outputs/rule_report.json

# Compliance Self-Check - Risk assessment for new settlement data
python -m src.cli check -i data/sample_claims.csv -o outputs/compliance_report.json

# HTML Visualization Report - Generate interactive report viewable in browser
python -m src.cli serve -i data/sample_claims.csv -o outputs/visual_report.html --open
```

### Subcommand Details

#### `mine` — Rule Mining

```
python -m src.cli mine -i <input CSV> -o <output JSON> [options]
```

| Parameter | Description | Default |
|-----------|-------------|---------|
| `-i, --input` | Input settlement record CSV file path | `data/sample_claims.csv` |
| `-o, --output` | Output association rules JSON file path | `data/mined_rules.json` |
| `--min_support` | Minimum support (0.0~1.0), itemsets below this are filtered | `0.05` |
| `--min_confidence` | Minimum confidence (0.0~1.0), rules below this are filtered | `0.5` |
| `--top-n` | Maximum number of rules to output | `50` |

**Output Format** (JSON):
```json
{
  "rules": [
    {
      "id": "MRR-001",
      "antecedent": ["diagnosis_code=I10"],
      "consequent": ["denial=true"],
      "support": 0.15,
      "confidence": 0.72,
      "lift": 2.1,
      "risk_level": "high"
    }
  ]
}
```

#### `infer` — Causal Inference

```
python -m src.cli infer -i <input CSV> -o <output JSON> [options]
```

| Parameter | Description | Default |
|-----------|-------------|---------|
| `-i, --input` | Input settlement record CSV file path | `data/sample_claims.csv` |
| `-o, --output` | Output causal rules JSON file path | `data/causal_rules.json` |
| `--min_necessary_score` | Minimum causal score for necessary conditions | `0.5` |
| `--min_sufficient_score` | Minimum causal score for sufficient conditions | `0.3` |
| `--top-n` | Maximum number of rules to output | `50` |

**Output Format** (JSON):
```json
{
  "causal_rules": [
    {
      "id": "CR-001",
      "condition_type": "necessary",
      "condition": "surgery_code contains=MCC",
      "causal_score": 0.82,
      "description": "When surgery code contains MCC, it is a necessary rejection condition"
    }
  ]
}
```

#### `report` — Rule Documentation

```
python -m src.cli report -i <input CSV> -o <output JSON> [options]
```

Generates complete documentation containing association rules, causal rules, and minimal cutset rules, while printing high/medium/low risk rule summaries in the terminal.

| Parameter | Description | Default |
|-----------|-------------|---------|
| `-i, --input` | Input settlement record CSV file path | `data/sample_claims.csv` |
| `-o, --output` | Output rule documentation JSON path | `outputs/rule_report.json` |
| `--min_support` | Minimum support | `0.05` |
| `--min_confidence` | Minimum confidence | `0.5` |
| `--top-n` | Maximum number of rules per category | `50` |

#### `check` — Compliance Self-Check

```
python -m src.cli check -i <input CSV> -o <output JSON> [options]
```

Performs compliance self-check on new settlement records, outputting risk scores, high-risk fields, and correction suggestions for each record.

> **Prerequisite**: Need to run `mine` and `infer` first to generate rule files (`data/mined_rules.json` and `data/causal_rules.json`)

| Parameter | Description | Default |
|-----------|-------------|---------|
| `-i, --input` | Settlement record CSV file path to check | `data/sample_claims.csv` |
| `-o, --output` | Output compliance self-check report JSON path | `outputs/compliance_report.json` |
| `-p, --pattern_rules` | Association rules file path | `data/mined_rules.json` |
| `-c, --causal_rules` | Causal rules file path | `data/causal_rules.json` |

**Output Format** (JSON):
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
      "high_risk_fields": ["surgery_code=MCC", "diagnosis_code=I10"],
      "suggestions": ["Recommend reviewing surgery operation reasonableness", "Check diagnosis and surgery matching"]
    }
  ]
}
```

#### `serve` — HTML Visualization Report

```
python -m src.cli serve -i <input CSV> -o <output HTML> [options]
```

Generates an interactive HTML report viewable in browser, containing rule network graphs, risk heatmaps, and rule classification dashboards.

| Parameter | Description | Default |
|-----------|-------------|---------|
| `-i, --input` | Input settlement record CSV file path | `data/sample_claims.csv` |
| `-o, --output` | Output HTML file path | `outputs/visual_report.html` |
| `--open` | Automatically open in browser after generation | `false` |

### Global Parameters

| Parameter | Description |
|-----------|-------------|
| `-v, --verbose` | Show detailed logs (DEBUG level) |
| `-q, --quiet` | Quiet mode, only output results, don't print summary |

### TypeScript CLI Enhanced Interface (Optional)

```bash
# Use Node.js interactive menu
npx ts-node bin/cli.ts

# Or via npm script
npm run cli
```

Provides colored output, interactive menus, and progress bars, suitable for manual exploration in the terminal.

## Output Format Description

### Terminal Output

All subcommands in non-quiet mode print summary tables in the terminal, example format:

```
=== Rule Mining Summary ===
Total records: 100
Frequent itemsets: 23
Association rules: 47
High risk rules: 8
Medium risk rules: 15
Low risk rules: 24
```

### JSON File Output

All subcommands support JSON format export for subsequent analysis or integration with hospital systems. See the subcommand descriptions above for JSON file structures.

### HTML Report

The HTML report generated by the `serve` command contains:

- **Rule Network Graph**: Shows associations between fields (SVG rendering, no network required)
- **Risk Heatmap**: Shows distribution of high-risk fields across categories
- **Rule Classification Dashboard**: Displays rule lists by high/medium/low risk classification
- **Rejection Rate Trend**: Basic rejection rate and coverage of various rule types

## Project Structure

```
medicare-risk-rule-infer/
├── src/                          # Python core code
│   ├── __init__.py
│   ├── data_models.py            # Data models (ClaimRecord, DenialFlag, etc.)
│   ├── data_loader.py            # CSV/Excel data loader
│   ├── preprocessor.py           # Data preprocessing (normalization, null handling)
│   ├── pattern_miner.py          # Frequent itemsets + association rule mining (Apriori)
│   ├── causal_inferrer.py        # Causal rule inference (necessary/sufficient conditions)
│   ├── minimal_cutset.py         # Minimal cutset analysis (Quine-McCluskey)
│   ├── rule_report_generator.py  # Rule documentation generation (natural language conversion)
│   ├── llm_explainer.py           # LLM rule explanation (supports OpenAI/Ollama)
│   ├── compliance_checker.py     # Compliance self-check engine
│   ├── visualizer.py              # HTML visualization report generation
│   └── cli.py                    # Python CLI entry point
├── bin/
│   └── cli.ts                    # TypeScript CLI interactive interface
├── data/
│   ├── sample_claims.csv         # Sample settlement data (100 records)
│   └── denial_reasons.json       # Denial reason code reference table
├── tests/                        # Unit tests
│   ├── test_pattern_miner.py
│   ├── test_causal_inferrer.py
│   ├── test_minimal_cutset.py
│   └── test_end_to_end.py
├── outputs/                      # Output directory (auto-created on run)
├── .env.example                  # Environment variable template
├── .gitignore
├── pyproject.toml               # Python package configuration
├── package.json                 # Node.js dependencies
├── tsconfig.json                # TypeScript configuration
├── requirements.txt             # Python dependencies
└── README.md
```

## CSV Data Format

Input CSV files should contain the following fields (`sample_claims.csv` as example):

| Field Name | Type | Description | Example |
|------------|------|-------------|---------|
| `case_id` | string | Case unique identifier | `CLM-001` |
| `icd_code` | string | Primary diagnosis ICD code | `I10` |
| `surgery_code` | string | Surgery/operation code | `MCC` |
| `billing_items` | string | Billing items (comma-separated) | `A001,B002,C003` |
| `amount` | float | Total amount (CNY) | `12500.00` |
| `quantity` | int | Quantity | `3` |
| `denial_flag` | bool | Rejection flag (0/1) | `1` |
| `denial_reason` | string | Denial reason code | `D001` |

> For detailed field descriptions, please refer to the denial reason code reference table in `data/denial_reasons.json`.

## Applicable Scenarios

| Role | Scenario | Usage |
|------|----------|-------|
| **Medical Insurance Office** | Pre-check before monthly settlement review, identify high-risk items in advance, reduce rejections | `check` subcommand |
| **Medical Affairs Department** | Understand which clinical behaviors most easily trigger rejections, optimize clinical pathways | `report` subcommand |
| **Information Technology Department** | Build rule knowledge base from historical data, support HIS/EMR system upgrades | `mine` + `infer` subcommands |
| **Quality Control Office** | Analyze rejection reason distribution, improve quality control rules and pre-alerts | `report` + `serve` subcommands |

## FAQ

**Q:提示规则文件不存在 when running `check`?**
> Need to run `mine` and `infer` subcommands first to generate rule files:
> ```bash
> python -m src.cli mine -i data/sample_claims.csv
> python -m src.cli infer -i data/sample_claims.csv
> ```

**Q: Rule count is 0 or very few?**
> Try lowering `--min_support` and `--min_confidence` parameters (e.g., `--min_support 0.01 --min_confidence 0.3`). Lower thresholds are needed when sample size is small.

**Q: LLM explanation function cannot be used?**
> Check if `OPENAI_API_KEY` environment variable is set, or configure `LOCAL_LLM_URL` to use Ollama local model. If neither is configured, the module will automatically fall back to local rule mapping explanation.

**Q: How to handle Excel format data?**
> Install `pandas` and `openpyxl` (`pip install pandas openpyxl`), the data loader will automatically recognize `.xlsx`/`.xls` files.

**Q: Sample data is too small, rule mining效果不佳?**
> It is recommended to prepare at least 200+ historical settlement records (containing sufficient rejection cases) to obtain more reliable rule mining results.

## Data Privacy Statement

This tool only processes data locally and will not upload any settlement records to external servers. LLM explanation features (if enabled) only send field names and rule descriptions to the API, without including original case details.

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
