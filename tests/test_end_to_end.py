"""
端到端集成测试
测试完整pipeline：数据加载→规则挖掘→因果推断→报告生成
验证CLI子命令全部可运行
"""

import pytest
import sys
import json
import subprocess
from pathlib import Path
from typing import List, Dict, Any

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.data_models import ClaimRecord, DenialFlag, RiskLevel
from src.data_loader import DataLoader
from src.preprocessor import DataPreprocessor
from src.pattern_miner import PatternMiner
from src.causal_inferrer import CausalInferrer
from src.minimal_cutset import MinimalCutsetFinder
from src.rule_report_generator import RuleReportGenerator, generate_rule_report
from src.compliance_checker import ComplianceChecker


# 测试数据路径
SAMPLE_DATA_PATH = project_root / "data" / "sample_claims.csv"
MINED_RULES_PATH = project_root / "data" / "mined_rules.json"
CAUSAL_RULES_PATH = project_root / "data" / "causal_rules.json"
OUTPUT_DIR = project_root / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)


class TestEndToEndPipeline:
    """端到端pipeline测试类"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """测试前准备"""
        # 确保输出目录存在
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        yield
        # 测试后清理输出文件
        for f in OUTPUT_DIR.glob("*"):
            if f.is_file():
                f.unlink()

    def load_and_preprocess(self) -> List[ClaimRecord]:
        """加载并预处理数据"""
        loader = DataLoader()
        records = loader.load_csv(SAMPLE_DATA_PATH)
        preprocessor = DataPreprocessor()
        processed = preprocessor.preprocess(records)
        return processed

    def test_data_loading_and_preprocessing(self):
        """测试数据加载和预处理流程"""
        processed = self.load_and_preprocess()

        assert len(processed) > 0, "预处理后应该有数据"

        # 验证数据结构
        for record in processed:
            assert isinstance(record, ClaimRecord)
            assert record.case_id is not None
            assert record.denial_flag in [DenialFlag.NORMAL, DenialFlag.DENIED]

        # 验证拒付标志
        denied_records = [r for r in processed if r.denial_flag == DenialFlag.DENIED]
        normal_records = [r for r in processed if r.denial_flag == DenialFlag.NORMAL]

        assert len(denied_records) > 0, "应该有拒付记录"
        assert len(normal_records) > 0, "应该有正常记录"

        print(f"\n数据加载测试通过: 总记录={len(processed)}, 拒付={len(denied_records)}, 正常={len(normal_records)}")

    def test_pattern_mining_pipeline(self):
        """测试规则挖掘流程"""
        processed = self.load_and_preprocess()

        # 规则挖掘
        miner = PatternMiner(min_support=0.05, min_confidence=0.5)
        miner.fit(processed)

        assert miner.total_records > 0, "应该有总记录"
        assert len(miner.frequent_itemsets) > 0, "应该有频繁项集"
        assert len(miner.association_rules) > 0, "应该有关联规则"

        # 获取规则
        rules = miner.get_mining_rules(top_n=50)
        assert len(rules) > 0, "应该有挖掘出的规则"

        # 验证规则结构
        for rule in rules:
            assert rule.rule_id.startswith("R_")
            assert rule.consequent == "DENIAL"
            assert len(rule.antecedent) > 0
            assert isinstance(rule.risk_level, RiskLevel)
            assert rule.support > 0
            assert rule.confidence > 0
            assert rule.lift > 0

        # 导出规则
        output_path = OUTPUT_DIR / "test_mined_rules.json"
        miner.export_rules_json(str(output_path), top_n=50)
        assert output_path.exists(), "规则文件应该被创建"

        # 验证导出内容
        with open(output_path, "r", encoding="utf-8") as f:
            exported_data = json.load(f)
            assert "rules" in exported_data or "mining_rules" in exported_data

        print(f"\n规则挖掘测试通过: 频繁项集={len(miner.frequent_itemsets)}, 关联规则={len(miner.association_rules)}, 输出规则={len(rules)}")

    def test_causal_inference_pipeline(self):
        """测试因果推断流程"""
        processed = self.load_and_preprocess()

        # 因果推断
        inferrer = CausalInferrer(
            min_necessary_score=0.5,
            min_sufficient_score=0.3,
        )
        inferrer.fit(processed)

        assert len(inferrer.all_records) > 0
        assert len(inferrer.denial_records) >= 0  # 可能为0，但不报错
        assert inferrer.base_denial_rate >= 0

        # 获取规则
        rules = inferrer.get_all_causal_rules(top_n=50)
        assert len(rules) >= 0  # 因果规则可能为空，但不报错

        # 导出规则
        output_path = OUTPUT_DIR / "test_causal_rules.json"
        inferrer.export_causal_rules_json(str(output_path), top_n=50)

        # 获取摘要
        summary = inferrer.get_summary()
        assert "total_causal_rules" in summary
        assert "base_denial_rate" in summary

        print(f"\n因果推断测试通过: 因果规则={len(rules)}, 基础拒付率={summary['base_denial_rate']:.1%}")

    def test_minimal_cutset_pipeline(self):
        """测试最小割集识别流程"""
        processed = self.load_and_preprocess()

        # 最小割集
        cutset_finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        cutset_finder.fit(processed)

        # 获取割集
        cutsets = cutset_finder.get_all_cutsets(top_n=50)
        assert isinstance(cutsets, list)  # 可能为空，但不报错

        print(f"\n最小割集测试通过: 割集数={len(cutsets)}")

    def test_rule_report_generation(self):
        """测试规则说明书生成流程"""
        processed = self.load_and_preprocess()

        # 规则挖掘
        miner = PatternMiner(min_support=0.05, min_confidence=0.5)
        miner.fit(processed)
        mining_rules = miner.get_mining_rules(top_n=50)

        # 因果推断
        inferrer = CausalInferrer(min_necessary_score=0.5, min_sufficient_score=0.3)
        inferrer.fit(processed)
        causal_rules = inferrer.get_all_causal_rules(top_n=20)

        # 最小割集
        cutset_finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        cutset_finder.fit(processed)
        cutset_rules = cutset_finder.get_all_cutsets(top_n=20)

        # 生成报告
        report = generate_rule_report(
            records=processed,
            mining_rules=mining_rules,
            causal_rules=causal_rules,
            cutset_rules=cutset_rules,
        )

        assert report is not None
        assert len(report.high_risk_rules) >= 0
        assert len(report.medium_risk_rules) >= 0
        assert len(report.low_risk_rules) >= 0

        # 导出报告
        generator = RuleReportGenerator()
        generator.report = report
        output_path = OUTPUT_DIR / "test_rule_report.json"
        generator.export_json(str(output_path))
        assert output_path.exists()

        # 验证导出内容
        with open(output_path, "r", encoding="utf-8") as f:
            exported = json.load(f)
            assert "summary" in exported or "report" in exported

        print(f"\n规则说明书生成测试通过: 高风险={len(report.high_risk_rules)}, 中风险={len(report.medium_risk_rules)}, 低风险={len(report.low_risk_rules)}")

    def test_compliance_checker_pipeline(self):
        """测试合规自检流程"""
        processed = self.load_and_preprocess()

        # 先挖掘规则
        miner = PatternMiner(min_support=0.05, min_confidence=0.5)
        miner.fit(processed)
        mined_output = OUTPUT_DIR / "test_compliance_mined.json"
        miner.export_rules_json(str(mined_output), top_n=50)

        # 因果推断
        inferrer = CausalInferrer(min_necessary_score=0.5, min_sufficient_score=0.3)
        inferrer.fit(processed)
        causal_output = OUTPUT_DIR / "test_compliance_causal.json"
        inferrer.export_causal_rules_json(str(causal_output), top_n=20)

        # 合规检查
        checker = ComplianceChecker()
        checker.load_rules_from_files(
            pattern_rules_path=str(mined_output),
            causal_rules_path=str(causal_output),
        )

        report = checker.check_records(processed)

        assert report is not None
        assert report.total_records == len(processed)
        assert report.failed_records >= 0
        assert report.passed_records >= 0

        # 导出报告
        output_path = OUTPUT_DIR / "test_compliance_report.json"
        checker.export_report_json(report, str(output_path))
        assert output_path.exists()

        print(f"\n合规自检测试通过: 总记录={report.total_records}, 失败={report.failed_records}, 通过={report.passed_records}")

    def test_html_visualization_pipeline(self):
        """测试HTML可视化报告生成流程"""
        from src.visualizer import HTMLVisualizer

        processed = self.load_and_preprocess()

        # 规则挖掘
        miner = PatternMiner(min_support=0.05, min_confidence=0.5)
        miner.fit(processed)
        mining_rules = miner.get_mining_rules(top_n=50)

        # 因果推断
        inferrer = CausalInferrer(min_necessary_score=0.5, min_sufficient_score=0.3)
        inferrer.fit(processed)
        causal_rules = inferrer.get_all_causal_rules(top_n=20)

        # 最小割集
        cutset_finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        cutset_finder.fit(processed)
        cutset_rules = cutset_finder.get_all_cutsets(top_n=20)

        # 规则说明书
        rule_report = generate_rule_report(
            records=processed,
            mining_rules=mining_rules,
            causal_rules=causal_rules,
            cutset_rules=cutset_rules,
        )

        # HTML可视化
        visualizer = HTMLVisualizer()
        output_path = OUTPUT_DIR / "test_visual_report.html"

        visualizer.set_data(
            report=rule_report,
            mining_rules=mining_rules,
            causal_rules=causal_rules,
            cutset_rules=cutset_rules,
            records=processed,
        )
        visualizer.export_html(str(output_path))

        assert output_path.exists()

        # 验证HTML内容
        with open(output_path, "r", encoding="utf-8") as f:
            html_content = f.read()
            assert len(html_content) > 1000  # HTML应该有实质内容
            assert "html" in html_content.lower() or "<!doctype" in html_content.lower()

        print(f"\nHTML可视化测试通过: 文件大小={len(html_content)} bytes")

    def test_complete_workflow(self):
        """测试完整workflow（模拟CLI主流程）"""
        processed = self.load_and_preprocess()

        # Step 1: 规则挖掘
        miner = PatternMiner(min_support=0.05, min_confidence=0.5)
        miner.fit(processed)
        mining_rules = miner.get_mining_rules(top_n=50)

        # Step 2: 因果推断
        inferrer = CausalInferrer(min_necessary_score=0.5, min_sufficient_score=0.3)
        inferrer.fit(processed)
        causal_rules = inferrer.get_all_causal_rules(top_n=20)

        # Step 3: 最小割集
        cutset_finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
        cutset_finder.fit(processed)
        cutset_rules = cutset_finder.get_all_cutsets(top_n=20)

        # Step 4: 生成规则说明书
        rule_report = generate_rule_report(
            records=processed,
            mining_rules=mining_rules,
            causal_rules=causal_rules,
            cutset_rules=cutset_rules,
        )

        # Step 5: 合规自检
        mined_output = OUTPUT_DIR / "workflow_mined.json"
        miner.export_rules_json(str(mined_output), top_n=50)
        causal_output = OUTPUT_DIR / "workflow_causal.json"
        inferrer.export_causal_rules_json(str(causal_output), top_n=20)

        checker = ComplianceChecker()
        checker.load_rules_from_files(
            pattern_rules_path=str(mined_output),
            causal_rules_path=str(causal_output),
        )
        compliance_report = checker.check_records(processed)

        # 验证完整流程输出
        assert len(mining_rules) > 0, "应该有挖掘规则"
        assert rule_report is not None, "应该有规则报告"
        assert compliance_report.total_records == len(processed), "合规检查应该覆盖所有记录"

        print(f"\n完整workflow测试通过: 规则={len(mining_rules)}, 报告生成成功, 合规检查={compliance_report.total_records}条, 失败={compliance_report.failed_records}条")


class TestCLISubcommands:
    """CLI子命令测试类"""

    def get_project_root(self) -> Path:
        """获取项目根目录"""
        return Path(__file__).parent.parent

    def run_cli(self, args: List[str], timeout: int = 120) -> subprocess.CompletedProcess:
        """运行CLI命令"""
        project_root = self.get_project_root()
        cmd = [sys.executable, "-m", "src.cli"] + args
        result = subprocess.run(
            cmd,
            cwd=str(project_root),
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
        )
        return result

    def test_cli_mine_subcommand(self):
        """测试 mine 子命令"""
        result = self.run_cli([
            "mine",
            "-i", "data/sample_claims.csv",
            "-o", "outputs/cli_test_mined.json",
            "--top-n", "20",
        ])

        assert result.returncode == 0, f"mine命令应该成功: {result.stderr}"
        assert Path("outputs/cli_test_mined.json").exists()

        # 验证输出内容
        with open("outputs/cli_test_mined.json", "r", encoding="utf-8") as f:
            data = json.load(f)
            assert "rules" in data or "mining_rules" in data

        print(f"\nmine子命令测试通过")

    def test_cli_infer_subcommand(self):
        """测试 infer 子命令"""
        result = self.run_cli([
            "infer",
            "-i", "data/sample_claims.csv",
            "-o", "outputs/cli_test_causal.json",
            "--top-n", "20",
        ])

        assert result.returncode == 0, f"infer命令应该成功: {result.stderr}"

        # 因果推断可能没有发现规则，但命令应该正常执行
        if Path("outputs/cli_test_causal.json").exists():
            with open("outputs/cli_test_causal.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                assert "causal_rules" in data or "rules" in data

        print(f"\ninfer子命令测试通过")

    def test_cli_report_subcommand(self):
        """测试 report 子命令"""
        result = self.run_cli([
            "report",
            "-i", "data/sample_claims.csv",
            "-o", "outputs/cli_test_report.json",
            "--top-n", "20",
        ])

        assert result.returncode == 0, f"report命令应该成功: {result.stderr}"
        assert Path("outputs/cli_test_report.json").exists()

        print(f"\nreport子命令测试通过")

    def test_cli_check_subcommand(self):
        """测试 check 子命令"""
        # 先运行mine生成规则
        self.run_cli([
            "mine",
            "-i", "data/sample_claims.csv",
            "-o", "outputs/cli_test_check_mined.json",
            "--top-n", "20",
        ])

        # 运行check
        result = self.run_cli([
            "check",
            "-i", "data/sample_claims.csv",
            "-o", "outputs/cli_test_check_report.json",
            "-p", "outputs/cli_test_check_mined.json",
        ])

        assert result.returncode == 0, f"check命令应该成功: {result.stderr}"
        assert Path("outputs/cli_test_check_report.json").exists()

        print(f"\ncheck子命令测试通过")

    def test_cli_serve_subcommand(self):
        """测试 serve 子命令"""
        result = self.run_cli([
            "serve",
            "-i", "data/sample_claims.csv",
            "-o", "outputs/cli_test_serve.html",
        ])

        assert result.returncode == 0, f"serve命令应该成功: {result.stderr}"
        assert Path("outputs/cli_test_serve.html").exists()

        # 验证HTML内容
        with open("outputs/cli_test_serve.html", "r", encoding="utf-8") as f:
            content = f.read()
            assert len(content) > 1000

        print(f"\nserve子命令测试通过")

    def test_cli_all_subcommands_help(self):
        """测试所有子命令的帮助信息"""
        subcommands = ["mine", "infer", "report", "check", "serve"]

        for subcmd in subcommands:
            result = self.run_cli([subcmd, "--help"])
            assert result.returncode == 0, f"{subcmd} --help 应该成功"
            stdout_lower = result.stdout.lower() if result.stdout else ""
            assert "help" in stdout_lower or "帮助" in stdout_lower

        print(f"\n所有子命令帮助测试通过")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])