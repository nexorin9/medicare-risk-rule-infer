#!/usr/bin/env node
"use strict";
/**
 * 医保风控规则反向推断 - Node.js/TypeScript CLI 包装器
 * 提供更友好的交互体验，调用 Python 后端
 */
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || (function () {
    var ownKeys = function(o) {
        ownKeys = Object.getOwnPropertyNames || function (o) {
            var ar = [];
            for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) ar[ar.length] = k;
            return ar;
        };
        return ownKeys(o);
    };
    return function (mod) {
        if (mod && mod.__esModule) return mod;
        var result = {};
        if (mod != null) for (var k = ownKeys(mod), i = 0; i < k.length; i++) if (k[i] !== "default") __createBinding(result, mod, k[i]);
        __setModuleDefault(result, mod);
        return result;
    };
})();
Object.defineProperty(exports, "__esModule", { value: true });
const child_process_1 = require("child_process");
const path = __importStar(require("path"));
const fs = __importStar(require("fs"));
const inquirer = require("inquirer");
const chalk = require("chalk");
const ora = require("ora");
// 获取项目根目录
const PROJECT_ROOT = path.resolve(__dirname, "..");
const DATA_DIR = path.join(PROJECT_ROOT, "data");
const OUTPUTS_DIR = path.join(PROJECT_ROOT, "outputs");
// 确保输出目录存在
if (!fs.existsSync(OUTPUTS_DIR)) {
    fs.mkdirSync(OUTPUTS_DIR, { recursive: true });
}
// Python 命令前缀
const PYTHON_CMD = process.platform === "win32" ? "python" : "python3";
const CLI_PATH = path.join(PROJECT_ROOT, "src", "cli.py");
/**
 * 执行 Python CLI 命令
 */
async function runPythonCommand(args, options = {}) {
    const { spinner, verbose } = options;
    return new Promise((resolve, reject) => {
        if (spinner) {
            spinner.start();
        }
        const proc = (0, child_process_1.spawn)(PYTHON_CMD, ["-m", "src.cli", ...args], {
            cwd: PROJECT_ROOT,
            env: { ...process.env, PYTHONPATH: path.join(PROJECT_ROOT, "src") },
        });
        let stdout = "";
        let stderr = "";
        proc.stdout?.on("data", (data) => {
            const text = data.toString();
            stdout += text;
            if (verbose && spinner) {
                spinner.stopAndPersist({ text });
            }
        });
        proc.stderr?.on("data", (data) => {
            const text = data.toString();
            stderr += text;
        });
        proc.on("close", (code) => {
            if (spinner) {
                spinner.stop();
            }
            if (code === 0) {
                resolve(0);
            }
            else {
                console.error(chalk.red(`命令执行失败 (退出码: ${code})`));
                if (stderr) {
                    console.error(chalk.gray(stderr));
                }
                reject(code);
            }
        });
        proc.on("error", (err) => {
            if (spinner) {
                spinner.stop();
            }
            console.error(chalk.red(`执行错误: ${err.message}`));
            reject(err);
        });
    });
}
/**
 * 显示主菜单
 */
async function showMainMenu() {
    const choices = [
        {
            name: `${chalk.blue("1. 规则挖掘")} - 从历史拒付数据中挖掘关联规则`,
            value: "mine",
            short: "规则挖掘",
        },
        {
            name: `${chalk.cyan("2. 因果推断")} - 推断字段与拒付的因果关系`,
            value: "infer",
            short: "因果推断",
        },
        {
            name: `${chalk.green("3. 规则说明书")} - 生成可读的风控规则说明`,
            value: "report",
            short: "规则说明书",
        },
        {
            name: `${chalk.yellow("4. 合规自检")} - 对新结算数据进行合规检查`,
            value: "check",
            short: "合规自检",
        },
        {
            name: `${chalk.magenta("5. HTML报告")} - 生成可视化HTML报告`,
            value: "serve",
            short: "HTML报告",
        },
        {
            name: `${chalk.gray("6. 退出")}`,
            value: "exit",
            short: "退出",
        },
    ];
    const { action } = await inquirer.prompt({
        type: "list",
        name: "action",
        message: chalk.bold("\n🏥 医保风控规则反向推断与自检台\n"),
        choices,
        pageSize: 8,
    });
    return action;
}
/**
 * 获取输入文件路径
 */
async function getInputFile(defaultFile) {
    const samplePath = path.join(DATA_DIR, "sample_claims.csv");
    const { useDefault } = await inquirer.prompt({
        type: "confirm",
        name: "useDefault",
        message: `使用默认示例数据 (${chalk.gray(samplePath)})?`,
        default: true,
    });
    if (useDefault) {
        return samplePath;
    }
    const { customPath } = await inquirer.prompt({
        type: "input",
        name: "customPath",
        message: "请输入CSV文件路径:",
        validate: (input) => {
            if (!input.trim())
                return "路径不能为空";
            if (!fs.existsSync(input))
                return "文件不存在";
            return true;
        },
    });
    return customPath;
}
/**
 * 获取输出文件路径
 */
async function getOutputFile(defaultFile, extension) {
    const defaultPath = path.join(OUTPUTS_DIR, `${defaultFile}.${extension}`);
    const { useDefault } = await inquirer.prompt({
        type: "confirm",
        name: "useDefault",
        message: `使用默认输出路径 (${chalk.gray(defaultPath)})?`,
        default: true,
    });
    if (useDefault) {
        return defaultPath;
    }
    const { customPath } = await inquirer.prompt({
        type: "input",
        name: "customPath",
        message: `请输入输出${extension.toUpperCase()}文件路径:`,
        validate: (input) => {
            if (!input.trim())
                return "路径不能为空";
            return true;
        },
    });
    return customPath;
}
/**
 * 获取挖掘参数
 */
async function getMiningParams() {
    const { minSupport } = await inquirer.prompt({
        type: "number",
        name: "minSupport",
        message: "最小支持度 (0.01-1.0):",
        default: 0.05,
        validate: (input) => {
            const val = Number(input);
            if (isNaN(val) || val < 0.01 || val > 1) {
                return "请输入0.01-1之间的数值";
            }
            return true;
        },
    });
    const { minConfidence } = await inquirer.prompt({
        type: "number",
        name: "minConfidence",
        message: "最小置信度 (0.1-1.0):",
        default: 0.5,
        validate: (input) => {
            const val = Number(input);
            if (isNaN(val) || val < 0.1 || val > 1) {
                return "请输入0.1-1之间的数值";
            }
            return true;
        },
    });
    const { topN } = await inquirer.prompt({
        type: "number",
        name: "topN",
        message: "输出前N条规则:",
        default: 50,
        validate: (input) => {
            const val = Number(input);
            if (isNaN(val) || val < 1) {
                return "请输入大于0的整数";
            }
            return true;
        },
    });
    return { minSupport, minConfidence, topN };
}
/**
 * 规则挖掘命令
 */
async function cmdMine() {
    console.log(chalk.blue("\n📊 开始规则挖掘..."));
    const inputFile = await getInputFile("sample_claims.csv");
    const outputFile = await getOutputFile("mined_rules", "json");
    const params = await getMiningParams();
    const spinner = ora({
        text: "正在挖掘关联规则...",
        color: "blue",
    }).start();
    try {
        await runPythonCommand([
            "mine",
            "-i",
            inputFile,
            "-o",
            outputFile,
            "--min-support",
            String(params.minSupport),
            "--min-confidence",
            String(params.minConfidence),
            "--top-n",
            String(params.topN),
        ], { spinner });
        console.log(chalk.green(`\n✅ 规则挖掘完成!`));
        console.log(chalk.gray(`   输出文件: ${outputFile}`));
    }
    catch {
        console.log(chalk.red("\n❌ 规则挖掘失败"));
    }
}
/**
 * 因果推断命令
 */
async function cmdInfer() {
    console.log(chalk.cyan("\n🔍 开始因果推断..."));
    const inputFile = await getInputFile("sample_claims.csv");
    const outputFile = await getOutputFile("causal_rules", "json");
    const { minNecessaryScore } = await inquirer.prompt({
        type: "number",
        name: "minNecessaryScore",
        message: "必要条件最小因果得分 (0.1-1.0):",
        default: 0.5,
    });
    const { minSufficientScore } = await inquirer.prompt({
        type: "number",
        name: "minSufficientScore",
        message: "充分条件最小因果得分 (0.1-1.0):",
        default: 0.3,
    });
    const { topN } = await inquirer.prompt({
        type: "number",
        name: "topN",
        message: "输出前N条规则:",
        default: 50,
    });
    const spinner = ora({
        text: "正在推断因果规则...",
        color: "cyan",
    }).start();
    try {
        await runPythonCommand([
            "infer",
            "-i",
            inputFile,
            "-o",
            outputFile,
            "--min-necessary-score",
            String(minNecessaryScore),
            "--min-sufficient-score",
            String(minSufficientScore),
            "--top-n",
            String(topN),
        ], { spinner });
        console.log(chalk.green(`\n✅ 因果推断完成!`));
        console.log(chalk.gray(`   输出文件: ${outputFile}`));
    }
    catch {
        console.log(chalk.red("\n❌ 因果推断失败"));
    }
}
/**
 * 规则说明书命令
 */
async function cmdReport() {
    console.log(chalk.green("\n📋 开始生成规则说明书..."));
    const inputFile = await getInputFile("sample_claims.csv");
    const outputFile = await getOutputFile("rule_report", "json");
    const params = await getMiningParams();
    const spinner = ora({
        text: "正在生成规则说明书...",
        color: "green",
    }).start();
    try {
        await runPythonCommand([
            "report",
            "-i",
            inputFile,
            "-o",
            outputFile,
            "--min-support",
            String(params.minSupport),
            "--min-confidence",
            String(params.minConfidence),
            "--top-n",
            String(params.topN),
        ], { spinner });
        console.log(chalk.green(`\n✅ 规则说明书生成完成!`));
        console.log(chalk.gray(`   输出文件: ${outputFile}`));
    }
    catch {
        console.log(chalk.red("\n❌ 规则说明书生成失败"));
    }
}
/**
 * 合规自检命令
 */
async function cmdCheck() {
    console.log(chalk.yellow("\n🔎 开始合规自检..."));
    const inputFile = await getInputFile("sample_claims.csv");
    const outputFile = await getOutputFile("compliance_report", "json");
    const patternRulesPath = path.join(DATA_DIR, "mined_rules.json");
    const causalRulesPath = path.join(DATA_DIR, "causal_rules.json");
    if (!fs.existsSync(patternRulesPath)) {
        console.log(chalk.red(`\n❌ 关联规则文件不存在: ${patternRulesPath}`));
        console.log(chalk.yellow("   请先运行「规则挖掘」生成规则文件"));
        return;
    }
    const spinner = ora({
        text: "正在执行合规自检...",
        color: "yellow",
    }).start();
    try {
        const args = [
            "check",
            "-i",
            inputFile,
            "-o",
            outputFile,
            "-p",
            patternRulesPath,
        ];
        if (fs.existsSync(causalRulesPath)) {
            args.push("-c", causalRulesPath);
        }
        await runPythonCommand(args, { spinner });
        console.log(chalk.green(`\n✅ 合规自检完成!`));
        console.log(chalk.gray(`   输出文件: ${outputFile}`));
    }
    catch {
        console.log(chalk.red("\n❌ 合规自检失败"));
    }
}
/**
 * HTML报告命令
 */
async function cmdServe() {
    console.log(chalk.magenta("\n🌐 开始生成HTML可视化报告..."));
    const inputFile = await getInputFile("sample_claims.csv");
    const outputFile = await getOutputFile("visual_report", "html");
    const { openBrowser } = await inquirer.prompt({
        type: "confirm",
        name: "openBrowser",
        message: "生成后自动在浏览器中打开?",
        default: false,
    });
    const spinner = ora({
        text: "正在生成HTML报告...",
        color: "magenta",
    }).start();
    try {
        const args = [
            "serve",
            "-i",
            inputFile,
            "-o",
            outputFile,
        ];
        if (openBrowser) {
            args.push("--open");
        }
        await runPythonCommand(args, { spinner });
        console.log(chalk.green(`\n✅ HTML报告生成完成!`));
        console.log(chalk.gray(`   输出文件: ${outputFile}`));
    }
    catch {
        console.log(chalk.red("\n❌ HTML报告生成失败"));
    }
}
/**
 * 显示欢迎信息
 */
function showBanner() {
    console.log(chalk.bold.blue(`
╔═══════════════════════════════════════════════════════════════╗
║                                                               ║
║   🏥 医保风控规则反向推断与自检台                               ║
║   Medicare Risk Rule Infer & Self-Check Console               ║
║                                                               ║
║   基于历史拒付案例，用规则挖掘与因果推断技术                   ║
║   反向推断医保风控规则，生成合规自检清单                       ║
║                                                               ║
╚═══════════════════════════════════════════════════════════════╝
    `));
}
/**
 * 主入口
 */
async function main() {
    showBanner();
    // 检查 Python 环境
    const spinner = ora({
        text: "检查Python环境...",
        color: "blue",
    }).start();
    try {
        await runPythonCommand(["--help"], { spinner });
    }
    catch {
        spinner.fail();
        console.log(chalk.red("\n❌ 无法运行Python CLI。请确保已安装Python 3.8+"));
        console.log(chalk.gray(`   尝试运行: ${PYTHON_CMD} -m src.cli --help`));
        process.exit(1);
    }
    // 主循环
    while (true) {
        try {
            const action = await showMainMenu();
            switch (action) {
                case "mine":
                    await cmdMine();
                    break;
                case "infer":
                    await cmdInfer();
                    break;
                case "report":
                    await cmdReport();
                    break;
                case "check":
                    await cmdCheck();
                    break;
                case "serve":
                    await cmdServe();
                    break;
                case "exit":
                    console.log(chalk.blue("\n👋 再见!\n"));
                    process.exit(0);
            }
            // 继续或退出
            const { again } = await inquirer.prompt({
                type: "confirm",
                name: "again",
                message: "\n继续操作?",
                default: true,
            });
            if (!again) {
                console.log(chalk.blue("\n👋 再见!\n"));
                process.exit(0);
            }
        }
        catch (err) {
            console.error(chalk.red(`\n错误: ${err}`));
        }
    }
}
// 运行
main().catch((err) => {
    console.error(chalk.red(`Fatal error: ${err}`));
    process.exit(1);
});
