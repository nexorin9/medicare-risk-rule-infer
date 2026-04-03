"""
医保风控规则反向推断 - Python CLI入口
支持子命令：mine（规则挖掘）、infer（因果推断）、report（规则说明书）、
check（合规自检）、serve（HTML报告）
"""

import argparse
import sys
import json
from pathlib import Path
from typing import Optional, List

from .data_models import DenialFlag
from .data_loader import DataLoader
from .preprocessor import DataPreprocessor
from .pattern_miner import PatternMiner
from .causal_inferrer import CausalInferrer
from .minimal_cutset import MinimalCutsetFinder
from .rule_report_generator import RuleReportGenerator, generate_rule_report
from .compliance_checker import ComplianceChecker
from .visualizer import HTMLVisualizer


def setup_logging(verbose: bool = False, quiet: bool = False):
    """设置日志输出级别"""
    import logging
    if quiet:
        level = logging.ERROR
    elif verbose:
        level = logging.DEBUG
    else:
        level = logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    return logging.getLogger(__name__)


def cmd_mine(args):
    """执行规则挖掘"""
    logger = setup_logging(args.verbose, args.quiet)
    logger.info("开始规则挖掘...")

    # 加载数据
    loader = DataLoader()
    records = loader.load_csv(args.input)
    logger.info(f"加载了 {len(records)} 条原始记录")

    # 预处理
    preprocessor = DataPreprocessor()
    processed = preprocessor.preprocess(records)
    logger.info(f"预处理后 {len(processed)} 条记录")

    # 规则挖掘
    miner = PatternMiner(
        min_support=args.min_support,
        min_confidence=args.min_confidence,
    )
    miner.fit(processed)
    logger.info(f"发现 {len(miner.frequent_itemsets)} 个频繁项集")
    logger.info(f"生成 {len(miner.association_rules)} 条关联规则")

    # 获取规则
    rules = miner.get_mining_rules(top_n=args.top_n)
    logger.info(f"输出前 {len(rules)} 条规则")

    # 导出
    output_path = args.output or "data/mined_rules.json"
    miner.export_rules_json(output_path, top_n=args.top_n)
    logger.info(f"规则已导出到: {output_path}")

    # 打印摘要
    if not args.quiet:
        summary = miner.get_frequent_itemsets_summary()
        print(f"\n=== 规则挖掘摘要 ===")
        print(f"总记录数: {summary['total_frequent_itemsets']}")
        print(f"频繁项集: {summary['total_frequent_itemsets']}")
        print(f"关联规则: {summary['total_association_rules']}")
        print(f"高风险规则: {sum(1 for r in rules if r.risk_level.value == 'high')}")
        print(f"中风险规则: {sum(1 for r in rules if r.risk_level.value == 'medium')}")
        print(f"低风险规则: {sum(1 for r in rules if r.risk_level.value == 'low')}")

    return 0


def cmd_infer(args):
    """执行因果推断"""
    logger = setup_logging(args.verbose, args.quiet)
    logger.info("开始因果推断...")

    # 加载数据
    loader = DataLoader()
    records = loader.load_csv(args.input)
    logger.info(f"加载了 {len(records)} 条原始记录")

    # 预处理
    preprocessor = DataPreprocessor()
    processed = preprocessor.preprocess(records)
    logger.info(f"预处理后 {len(processed)} 条记录")

    # 因果推断
    inferrer = CausalInferrer(
        min_necessary_score=args.min_necessary_score,
        min_sufficient_score=args.min_sufficient_score,
    )
    inferrer.fit(processed)

    # 获取规则
    rules = inferrer.get_all_causal_rules(top_n=args.top_n)
    logger.info(f"推断出 {len(rules)} 条因果规则")

    # 导出
    output_path = args.output or "data/causal_rules.json"
    inferrer.export_causal_rules_json(output_path, top_n=args.top_n)
    logger.info(f"因果规则已导出到: {output_path}")

    # 打印摘要
    if not args.quiet:
        summary = inferrer.get_summary()
        print(f"\n=== 因果推断摘要 ===")
        print(f"总因果规则: {summary['total_causal_rules']}")
        print(f"必要条件: {summary['necessary_conditions_count']}")
        print(f"充分条件: {summary['sufficient_conditions_count']}")
        print(f"基础拒付率: {summary['base_denial_rate']:.1%}")

    return 0


def cmd_report(args):
    """生成规则说明书"""
    logger = setup_logging(args.verbose, args.quiet)
    logger.info("开始生成规则说明书...")

    # 加载数据
    loader = DataLoader()
    records = loader.load_csv(args.input)
    logger.info(f"加载了 {len(records)} 条原始记录")

    # 预处理
    preprocessor = DataPreprocessor()
    processed = preprocessor.preprocess(records)
    logger.info(f"预处理后 {len(processed)} 条记录")

    # 规则挖掘
    miner = PatternMiner(min_support=args.min_support, min_confidence=args.min_confidence)
    miner.fit(processed)
    mining_rules = miner.get_mining_rules(top_n=args.top_n)
    logger.info(f"挖掘出 {len(mining_rules)} 条关联规则")

    # 因果推断
    inferrer = CausalInferrer(min_necessary_score=0.5, min_sufficient_score=0.3)
    inferrer.fit(processed)
    causal_rules = inferrer.get_all_causal_rules(top_n=args.top_n)
    logger.info(f"推断出 {len(causal_rules)} 条因果规则")

    # 最小割集
    cutset_finder = MinimalCutsetFinder(min_core_coverage=0.8, min_edge_coverage=0.2)
    cutset_finder.fit(processed)
    cutset_rules = cutset_finder.get_all_cutsets(top_n=args.top_n)
    logger.info(f"识别出 {len(cutset_rules)} 条割集规则")

    # 生成报告
    generator = RuleReportGenerator()
    report = generate_rule_report(
        records=processed,
        mining_rules=mining_rules,
        causal_rules=causal_rules,
        cutset_rules=cutset_rules,
    )

    # 导出
    output_path = args.output or "outputs/rule_report.json"
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    generator.report = report
    generator.export_json(output_path)
    logger.info(f"规则说明书已导出到: {output_path}")

    # 打印报告
    if not args.quiet:
        generator.print_report(
            max_high_risk=20,
            max_medium_risk=20,
            max_low_risk=20,
        )

    return 0


def cmd_check(args):
    """执行合规自检"""
    logger = setup_logging(args.verbose, args.quiet)
    logger.info("开始合规自检...")

    # 加载规则文件
    pattern_rules_path = args.pattern_rules or "data/mined_rules.json"
    causal_rules_path = args.causal_rules or "data/causal_rules.json"

    if not Path(pattern_rules_path).exists():
        print(f"错误: 规则文件不存在: {pattern_rules_path}")
        print("请先运行 'python -m src.cli mine' 生成规则文件")
        return 1

    # 加载数据
    loader = DataLoader()
    records = loader.load_csv(args.input)
    logger.info(f"加载了 {len(records)} 条待检查记录")

    # 预处理
    preprocessor = DataPreprocessor()
    processed = preprocessor.preprocess(records)
    logger.info(f"预处理后 {len(processed)} 条记录")

    # 创建合规检查器
    checker = ComplianceChecker()
    checker.load_rules_from_files(
        pattern_rules_path=pattern_rules_path,
        causal_rules_path=causal_rules_path if Path(causal_rules_path).exists() else None,
    )
    logger.info(f"加载了 {len(checker.pattern_rules)} 条关联规则")
    logger.info(f"加载了 {len(checker.causal_rules)} 条因果规则")

    # 执行检查
    report = checker.check_records(processed)
    logger.info(f"检查完成: {report.total_records} 条记录")

    # 导出
    output_path = args.output or "outputs/compliance_report.json"
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    checker.export_report_json(report, output_path)
    logger.info(f"合规自检报告已导出到: {output_path}")

    # 打印报告
    if not args.quiet:
        checker.print_report(report)

    return 0


def cmd_serve(args):
    """生成并打开HTML报告"""
    logger = setup_logging(args.verbose, args.quiet)
    logger.info("开始生成HTML可视化报告...")

    # 加载数据
    loader = DataLoader()
    records = loader.load_csv(args.input)
    logger.info(f"加载了 {len(records)} 条原始记录")

    # 预处理
    preprocessor = DataPreprocessor()
    processed = preprocessor.preprocess(records)
    logger.info(f"预处理后 {len(processed)} 条记录")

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

    # 生成规则说明书
    rule_report = generate_rule_report(
        records=processed,
        mining_rules=mining_rules,
        causal_rules=causal_rules,
        cutset_rules=cutset_rules,
    )

    # 生成HTML报告
    visualizer = HTMLVisualizer()
    output_path = args.output or "outputs/visual_report.html"
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    visualizer.set_data(
        report=rule_report,
        mining_rules=mining_rules,
        causal_rules=causal_rules,
        cutset_rules=cutset_rules,
        records=processed,
    )
    visualizer.export_html(output_path)
    logger.info(f"HTML报告已生成: {output_path}")

    if not args.quiet:
        print(f"\nHTML可视化报告已生成: {output_path}")
        print(f"请在浏览器中打开该文件查看")

        # 尝试自动打开浏览器
        if args.open:
            try:
                import webbrowser
                webbrowser.open(f"file://{Path(output_path).absolute()}")
                print("已在浏览器中打开")
            except Exception as e:
                print(f"无法自动打开浏览器: {e}")

    return 0


def create_parser():
    """创建命令行参数解析器"""
    parser = argparse.ArgumentParser(
        prog="medicare-risk-rule-infer",
        description="医保风控规则反向推断与自检台 - 基于历史拒付案例推断医保风控规则",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 规则挖掘
  python -m src.cli mine -i data/sample_claims.csv -o data/mined_rules.json

  # 因果推断
  python -m src.cli infer -i data/sample_claims.csv -o data/causal_rules.json

  # 生成规则说明书
  python -m src.cli report -i data/sample_claims.csv -o outputs/rule_report.json

  # 合规自检
  python -m src.cli check -i data/sample_claims.csv -o outputs/compliance_report.json

  # 生成HTML可视化报告
  python -m src.cli serve -i data/sample_claims.csv -o outputs/visual_report.html
        """
    )

    # 全局参数
    parser.add_argument("-v", "--verbose", action="store_true", help="显示详细日志")
    parser.add_argument("-q", "--quiet", action="store_true", help="静默模式，只输出结果")

    # 子命令
    subparsers = parser.add_subparsers(dest="command", help="可用子命令")

    # mine 子命令 - 规则挖掘
    parser_mine = subparsers.add_parser("mine", help="执行拒付模式挖掘")
    parser_mine.add_argument("-i", "--input", default="data/sample_claims.csv", help="输入CSV文件路径")
    parser_mine.add_argument("-o", "--output", default=None, help="输出JSON文件路径")
    parser_mine.add_argument("--min-support", type=float, default=0.05, help="最小支持度 (默认: 0.05)")
    parser_mine.add_argument("--min-confidence", type=float, default=0.5, help="最小置信度 (默认: 0.5)")
    parser_mine.add_argument("--top-n", type=int, default=50, help="输出前N条规则 (默认: 50)")
    parser_mine.set_defaults(func=cmd_mine)

    # infer 子命令 - 因果推断
    parser_infer = subparsers.add_parser("infer", help="执行因果规则推断")
    parser_infer.add_argument("-i", "--input", default="data/sample_claims.csv", help="输入CSV文件路径")
    parser_infer.add_argument("-o", "--output", default=None, help="输出JSON文件路径")
    parser_infer.add_argument("--min-necessary-score", type=float, default=0.5, help="必要条件最小因果得分 (默认: 0.5)")
    parser_infer.add_argument("--min-sufficient-score", type=float, default=0.3, help="充分条件最小因果得分 (默认: 0.3)")
    parser_infer.add_argument("--top-n", type=int, default=50, help="输出前N条规则 (默认: 50)")
    parser_infer.set_defaults(func=cmd_infer)

    # report 子命令 - 规则说明书
    parser_report = subparsers.add_parser("report", help="生成风控规则说明书")
    parser_report.add_argument("-i", "--input", default="data/sample_claims.csv", help="输入CSV文件路径")
    parser_report.add_argument("-o", "--output", default=None, help="输出JSON文件路径")
    parser_report.add_argument("--min-support", type=float, default=0.05, help="最小支持度 (默认: 0.05)")
    parser_report.add_argument("--min-confidence", type=float, default=0.5, help="最小置信度 (默认: 0.5)")
    parser_report.add_argument("--top-n", type=int, default=50, help="输出前N条规则 (默认: 50)")
    parser_report.set_defaults(func=cmd_report)

    # check 子命令 - 合规自检
    parser_check = subparsers.add_parser("check", help="执行结算记录合规自检")
    parser_check.add_argument("-i", "--input", default="data/sample_claims.csv", help="输入CSV文件路径")
    parser_check.add_argument("-o", "--output", default=None, help="输出JSON文件路径")
    parser_check.add_argument("-p", "--pattern-rules", default="data/mined_rules.json", help="关联规则文件路径")
    parser_check.add_argument("-c", "--causal-rules", default="data/causal_rules.json", help="因果规则文件路径")
    parser_check.set_defaults(func=cmd_check)

    # serve 子命令 - HTML可视化报告
    parser_serve = subparsers.add_parser("serve", help="生成HTML可视化报告")
    parser_serve.add_argument("-i", "--input", default="data/sample_claims.csv", help="输入CSV文件路径")
    parser_serve.add_argument("-o", "--output", default=None, help="输出HTML文件路径")
    parser_serve.add_argument("--open", action="store_true", help="生成后自动在浏览器中打开")
    parser_serve.set_defaults(func=cmd_serve)

    return parser


def main():
    """CLI主入口"""
    parser = create_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    try:
        return args.func(args)
    except FileNotFoundError as e:
        print(f"错误: 文件不存在 - {e}")
        return 1
    except Exception as e:
        print(f"错误: {e}")
        if getattr(args, "verbose", False):
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
