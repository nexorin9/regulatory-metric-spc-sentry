"""
main.py - Python CLI 入口
使用 argparse 解析命令行参数，调用 SPC 分析引擎，输出报告
"""

import argparse
import sys
import json
from pathlib import Path
from typing import Optional, List

from .spc.spc_engine import run_spc, SPCConfig, SPCResult
from .reporting.json_reporter import JSONReporter
from .reporting.html_reporter import HTMLReporter
from .reporting.cli_output import generate_cli_output, OutputMode


def parse_args(args: Optional[List[str]] = None) -> argparse.Namespace:
    """
    解析命令行参数

    Args:
        args: 命令行参数列表，默认为 sys.argv

    Returns:
        argparse.Namespace: 解析后的参数
    """
    parser = argparse.ArgumentParser(
        prog="regulatory-metric-spc-sentry",
        description="卫健委上报指标统计异常检测系统 - 用 EWMA 控制图建立医院上报指标的历史基线，检测统计异常",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m src.python.main --data data/samples/ --format cli
  python -m src.python.main --data data/samples/ --format json --output report.json
  python -m src.python.main --data data/samples/ --format html --output report.html --lambda 0.3 --k 3
  python -m src.python.main --data data/samples/ --format json --output report.json --verbose
  python -m src.python.main --data single_file.csv --format cli --window 24
  python -m src.python.main --config config.json --data data/samples/

批量分析（目录 + JSON 格式）:
  python -m src.python.main --data data/samples/ --format json --output summary.json
  python -m src.python.main --data data/samples/ --format json --output summary.json --top-k 20
  python -m src.python.main --data data/samples/ --format json --output summary.json --verbose --top-k 50
        """
    )

    # 数据源参数
    parser.add_argument(
        "--data", "-d",
        type=str,
        required=True,
        help="数据文件路径（CSV/Excel）或目录路径（批量分析目录下所有 CSV）"
    )

    # 配置参数
    parser.add_argument(
        "--config", "-c",
        type=str,
        default=None,
        help="配置文件路径（JSON），包含 SPC 参数配置"
    )

    # 输出参数
    parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="输出文件路径（用于 json/html 格式）"
    )

    parser.add_argument(
        "--format", "-f",
        type=str,
        choices=["json", "html", "cli"],
        default="cli",
        help="输出格式: json（结构化 JSON）、html（交互式控制图）、cli（彩色终端输出），默认 cli"
    )

    # SPC 参数
    parser.add_argument(
        "--lambda", "-l",
        type=float,
        dest="lambda_",
        default=None,
        help="EWMA 衰减因子 λ（默认 0.3，范围 0.1-0.5）"
    )

    parser.add_argument(
        "--k",
        type=float,
        default=None,
        help="控制限倍数 k（默认 3.0，对应约 99.7%% 置信区间）"
    )

    parser.add_argument(
        "--window", "-w",
        type=int,
        dest="window_size",
        default=None,
        help="基线滑动窗口大小（默认 0 表示使用全部历史数据）"
    )

    # 输出模式
    parser.add_argument(
        "--mode", "-m",
        type=str,
        choices=["concise", "normal", "detailed"],
        default="normal",
        help="CLI 输出模式: concise（仅 CRITICAL）、normal（WARN 及以上）、detailed（全部），默认 normal"
    )

    # 详细输出
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="显示详细输出（包括调试信息）"
    )

    # 颜色输出控制
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="禁用彩色输出"
    )

    # Top-K 告警数量（批量模式）
    parser.add_argument(
        "--top-k",
        type=int,
        default=10,
        help="批量分析时在汇总 JSON 中包含 top-k 最严重告警（默认 10）"
    )

    return parser.parse_args(args)


def load_config(config_path: str) -> dict:
    """
    从 JSON 文件加载配置

    Args:
        config_path: 配置文件路径

    Returns:
        dict: 配置字典
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_spc_config(args: argparse.Namespace, config_dict: Optional[dict] = None) -> SPCConfig:
    """
    根据命令行参数和配置文件构建 SPCConfig

    Args:
        args: 命令行参数
        config_dict: 配置文件字典

    Returns:
        SPCConfig: SPC 配置对象
    """
    # 默认配置
    lambda_ = 0.3
    k = 3.0
    window_size = 0

    # 从配置文件加载
    if config_dict:
        lambda_ = config_dict.get("lambda", config_dict.get("lambda_", lambda_))
        k = config_dict.get("k", k)
        window_size = config_dict.get("window_size", window_size)

    # 命令行参数覆盖配置文件
    if args.lambda_ is not None:
        lambda_ = args.lambda_
    if args.k is not None:
        k = args.k
    if args.window_size is not None:
        window_size = args.window_size

    return SPCConfig(
        lambda_=lambda_,
        k=k,
        window_size=window_size
    )


def load_data(data_path: str, verbose: bool = False) -> "pd.DataFrame":
    """
    加载数据文件或目录下所有 CSV

    Args:
        data_path: 数据文件或目录路径
        verbose: 是否显示详细输出

    Returns:
        pd.DataFrame: 合并后的 DataFrame
    """
    import pandas as pd

    path = Path(data_path)

    if not path.exists():
        raise FileNotFoundError(f"数据路径不存在: {data_path}")

    if path.is_file():
        # 单文件
        suffix = path.suffix.lower()
        if suffix == ".csv":
            from .adapters.csv_loader import load_csv
            return load_csv(str(path))
        elif suffix in [".xlsx", ".xls"]:
            from .adapters.excel_loader import load_excel
            return load_excel(str(path))
        else:
            raise ValueError(f"不支持的文件格式: {suffix}，仅支持 CSV/Excel")
    else:
        # 目录：批量加载所有 CSV
        csv_files = sorted(path.glob("*.csv"))
        if not csv_files:
            raise ValueError(f"目录下没有找到 CSV 文件: {path}")

        from .adapters.csv_loader import load_csv
        dfs = []
        for csv_file in csv_files:
            try:
                df = load_csv(str(csv_file))
                dfs.append(df)
                if verbose:
                    print(f"加载: {csv_file.name} - {len(df)} 行", file=sys.stderr)
            except Exception as e:
                print(f"警告: 加载 {csv_file.name} 失败: {e}", file=sys.stderr)

        if not dfs:
            raise ValueError("没有成功加载任何数据文件")

        return pd.concat(dfs, ignore_index=True)


def is_directory(path: str) -> bool:
    """检查路径是否为目录"""
    return Path(path).is_dir()


def _sanitize_dict(obj: dict) -> dict:
    """清理字典中的 NaN、Infinity 等无效 JSON 值"""
    import math

    def sanitize(value):
        if isinstance(value, float):
            if math.isnan(value) or math.isinf(value):
                return None
            return value
        elif isinstance(value, dict):
            return {k: sanitize(v) for k, v in value.items()}
        elif isinstance(value, list):
            return [sanitize(item) for item in value]
        elif isinstance(value, tuple):
            return tuple(sanitize(item) for item in value)
        return value

    return sanitize(obj)


def get_csv_files(directory: str) -> List[Path]:
    """获取目录下所有 CSV 文件"""
    return sorted(Path(directory).glob("*.csv"))


def run_batch_analysis(
    data_path: str,
    spc_config: SPCConfig,
    verbose: bool = False,
    top_k: int = 10
) -> dict:
    """
    批量分析模式下运行 SPC 分析（每个 CSV 文件单独分析）

    Args:
        data_path: 数据目录路径
        spc_config: SPC 配置
        verbose: 是否显示详细输出
        top_k: 汇总 JSON 中包含的 top-k 最严重告警数量

    Returns:
        dict: 包含所有分析结果的汇总字典
    """
    import pandas as pd
    from datetime import datetime

    csv_files = get_csv_files(data_path)
    if not csv_files:
        raise ValueError(f"目录下没有找到 CSV 文件: {data_path}")

    all_metrics = []
    all_alerts = []
    file_results = []

    for csv_file in csv_files:
        try:
            if verbose:
                print(f"分析: {csv_file.name}", file=sys.stderr)

            # 加载单个 CSV
            from .adapters.csv_loader import load_csv
            df = load_csv(str(csv_file))

            # 为单个 CSV 创建独立分析结果
            metric_names = df["metric_name"].unique()
            file_metric_results = []

            for metric_name in metric_names:
                try:
                    metric_result = run_spc(df, config=spc_config, metric_names=[metric_name])
                    for name, m in metric_result.metrics.items():
                        # 转换为字典格式
                        metric_dict = {
                            "metric_name": m.metric_name,
                            "source_file": csv_file.name,
                            "baseline": {
                                "mean": m.baseline.mean,
                                "std": m.baseline.std,
                                "window_size": m.baseline.window_size,
                                "n_samples": m.baseline.n_samples,
                            },
                            "ewma": {
                                "ewma_values": [float(v) for v in m.ewma_result.ewma_values],
                                "dates": [str(d) for d in m.ewma_result.dates],
                                "original_values": [float(v) for v in m.ewma_result.original_values],
                            },
                            "control_limits": {
                                "ucl": m.control_limits.ucl,
                                "lcl": m.control_limits.lcl,
                                "center_line": m.control_limits.center_line,
                            },
                            "alerts": [a.to_dict() for a in m.alerts],
                            "n_data_points": m.n_data_points,
                        }
                        file_metric_results.append(metric_dict)
                        all_metrics.append(metric_dict)

                        # 收集告警
                        for alert in m.alerts:
                            alert_dict = alert.to_dict()
                            alert_dict["metric_name"] = m.metric_name
                            alert_dict["source_file"] = csv_file.name
                            all_alerts.append(alert_dict)
                except Exception as e:
                    print(f"警告: 指标 '{metric_name}' 分析失败: {e}", file=sys.stderr)

            file_results.append({
                "file": csv_file.name,
                "metrics": file_metric_results,
                "alerts_count": len([a for m in file_metric_results for a in m["alerts"]]),
            })

        except Exception as e:
            print(f"警告: 加载 {csv_file.name} 失败: {e}", file=sys.stderr)

    # 按严重程度排序告警
    severity_order = {"CRITICAL": 0, "WARN": 1, "INFO": 2}
    all_alerts.sort(key=lambda a: (severity_order.get(a.get("severity", "INFO"), 2), a.get("date", "")))

    # 构建汇总结果
    summary = {
        "generated_at": datetime.now().isoformat(),
        "version": "1.0.0",
        "generator": "regulatory-metric-spc-sentry",
        "data_path": data_path,
        "total_files": len(file_results),
        "total_metrics": len(all_metrics),
        "total_alerts": len(all_alerts),
        "critical_alerts": sum(1 for a in all_alerts if a.get("severity") == "CRITICAL"),
        "warn_alerts": sum(1 for a in all_alerts if a.get("severity") == "WARN"),
        "info_alerts": sum(1 for a in all_alerts if a.get("severity") == "INFO"),
        "files": file_results,
        "metrics": all_metrics,
        "top_k_alerts": all_alerts[:top_k] if top_k > 0 else all_alerts,
        "all_alerts": all_alerts,
    }

    return summary


def run_analysis(data_path: str, spc_config: SPCConfig, verbose: bool = False) -> SPCResult:
    """
    运行 SPC 分析

    Args:
        data_path: 数据路径
        spc_config: SPC 配置
        verbose: 是否显示详细输出

    Returns:
        SPCResult: 分析结果
    """
    import pandas as pd

    if verbose:
        print(f"正在加载数据: {data_path}", file=sys.stderr)

    df = load_data(data_path, verbose=verbose)

    if verbose:
        print(f"数据加载完成: {len(df)} 行", file=sys.stderr)
        print(f"指标列表: {df['metric_name'].unique().tolist()}", file=sys.stderr)

    if verbose:
        print(f"开始 SPC 分析 (λ={spc_config.lambda_}, k={spc_config.k}, window={spc_config.window_size})...", file=sys.stderr)

    result = run_spc(df, config=spc_config)

    if verbose:
        print(f"分析完成: {result.summary['total_metrics']} 个指标, {result.summary['total_alerts']} 个告警", file=sys.stderr)

    return result


def main(args: Optional[List[str]] = None) -> int:
    """
    主入口函数

    Args:
        args: 命令行参数列表，默认为 sys.argv

    Returns:
        int: 退出码（0 正常，1 错误）
    """
    try:
        parsed_args = parse_args(args)

        # 加载配置文件
        config_dict = None
        if parsed_args.config:
            if parsed_args.verbose:
                print(f"加载配置文件: {parsed_args.config}", file=sys.stderr)
            config_dict = load_config(parsed_args.config)

        # 构建 SPC 配置
        spc_config = build_spc_config(parsed_args, config_dict)

        # 运行分析
        # 批量模式：目录 + JSON 格式时使用批量分析（每个 CSV 单独分析）
        if is_directory(parsed_args.data) and parsed_args.format == "json":
            if parsed_args.verbose:
                print(f"批量分析模式: 扫描 {parsed_args.data} 目录下所有 CSV 文件", file=sys.stderr)
            summary = run_batch_analysis(
                parsed_args.data,
                spc_config,
                verbose=parsed_args.verbose,
                top_k=parsed_args.top_k
            )

            # 清理 NaN/Infinity 值
            summary = _sanitize_dict(summary)

            # 输出
            if parsed_args.output:
                import json
                output_path = Path(parsed_args.output)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                with open(output_path, 'w', encoding='utf-8') as f:
                    json.dump(summary, f, ensure_ascii=False, indent=2)
                if parsed_args.verbose:
                    print(f"汇总 JSON 已写入: {parsed_args.output}", file=sys.stderr)
                    print(f"  文件数: {summary['total_files']}", file=sys.stderr)
                    print(f"  指标数: {summary['total_metrics']}", file=sys.stderr)
                    print(f"  告警数: {summary['total_alerts']} (CRITICAL: {summary['critical_alerts']}, WARN: {summary['warn_alerts']}, INFO: {summary['info_alerts']})", file=sys.stderr)
                    print(f"  Top-K 告警: {len(summary['top_k_alerts'])} 条", file=sys.stderr)
            else:
                import json
                print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            result = run_analysis(parsed_args.data, spc_config, verbose=parsed_args.verbose)

            # 根据格式输出
            if parsed_args.format == "json":
                reporter = JSONReporter()
                if parsed_args.output:
                    reporter.write(result, parsed_args.output)
                    if parsed_args.verbose:
                        print(f"JSON 报告已写入: {parsed_args.output}", file=sys.stderr)
                else:
                    reporter.print(result)

            elif parsed_args.format == "html":
                reporter = HTMLReporter()
                if parsed_args.output:
                    reporter.write(result, parsed_args.output)
                    if parsed_args.verbose:
                        print(f"HTML 报告已写入: {parsed_args.output}", file=sys.stderr)
                else:
                    print("错误: HTML 格式需要指定 --output 输出路径", file=sys.stderr)
                    return 1

            else:  # cli
                use_color = not parsed_args.no_color
                mode_map = {
                    "concise": OutputMode.CONCISE,
                    "normal": OutputMode.NORMAL,
                    "detailed": OutputMode.DETAILED,
                }
                mode = mode_map.get(parsed_args.mode, OutputMode.NORMAL)
                generate_cli_output(result, mode=mode, use_color=use_color)

        return 0

    except FileNotFoundError as e:
        print(f"错误: {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"错误: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已取消操作", file=sys.stderr)
        return 130
    except Exception as e:
        print(f"未知错误: {e}", file=sys.stderr)
        if parsed_args.verbose if 'parsed_args' in dir() else False:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())