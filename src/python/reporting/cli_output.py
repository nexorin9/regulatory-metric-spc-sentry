"""
CLI Output Module - CLI 彩色输出模块
在终端打印带颜色的分析摘要和告警列表
"""

import sys
from typing import Optional, List, Union
from enum import Enum

from ..spc.spc_engine import SPCResult, SPCMetricResult
from ..spc.rules import Alert, AlertSeverity


# ANSI 转义序列颜色代码
class Colors:
    """ANSI 颜色代码"""
    # 颜色
    BLUE = "\033[94m"      # INFO - 蓝色
    YELLOW = "\033[93m"    # WARN - 黄色
    RED = "\033[91m"       # CRITICAL - 红色
    GREEN = "\033[92m"     # 成功/正常 - 绿色
    CYAN = "\033[96m"      # 标题/信息 - 青色
    MAGENTA = "\033[95m"   # 特殊强调 - 洋红
    WHITE = "\033[97m"     # 白色

    # 样式
    BOLD = "\033[1m"
    DIM = "\033[2m"
    UNDERLINE = "\033[4m"

    # 重置
    RESET = "\033[0m"


class OutputMode(Enum):
    """输出模式"""
    CONCISE = "concise"    # 简洁模式：仅显示 CRITICAL
    NORMAL = "normal"      # 普通模式：显示 WARN 及以上
    DETAILED = "detailed"  # 详细模式：显示所有告警


def _get_severity_color(severity: AlertSeverity) -> str:
    """
    根据告警严重程度获取对应颜色

    Args:
        severity: 告警严重程度

    Returns:
        str: ANSI 颜色代码
    """
    if severity == AlertSeverity.CRITICAL:
        return Colors.RED + Colors.BOLD
    elif severity == AlertSeverity.WARN:
        return Colors.YELLOW
    else:  # INFO
        return Colors.BLUE


def _get_severity_label(severity: AlertSeverity) -> str:
    """
    获取告警严重程度标签

    Args:
        severity: 告警严重程度

    Returns:
        str: 告警等级标签
    """
    if severity == AlertSeverity.CRITICAL:
        return "CRITICAL"
    elif severity == AlertSeverity.WARN:
        return "WARN"
    else:
        return "INFO"


def _format_date(date_value) -> str:
    """
    格式化日期值

    Args:
        date_value: 日期值（可能是字符串或日期对象）

    Returns:
        str: 格式化后的日期字符串
    """
    date_str = str(date_value)
    # 如果是完整的 ISO 格式，提取日期部分
    if "T" in date_str:
        date_str = date_str.split("T")[0]
    elif " " in date_str:
        date_str = date_str.split(" ")[0]
    return date_str


def _should_show_alert(alert: Alert, mode: OutputMode) -> bool:
    """
    根据输出模式判断是否显示该告警

    Args:
        alert: 告警对象
        mode: 输出模式

    Returns:
        bool: 是否显示
    """
    if mode == OutputMode.CONCISE:
        return alert.severity == AlertSeverity.CRITICAL
    elif mode == OutputMode.NORMAL:
        return alert.severity in (AlertSeverity.CRITICAL, AlertSeverity.WARN)
    else:  # DETAILED
        return True


def print_alert(alert: Alert, use_color: bool = True) -> None:
    """
    打印单个告警

    输出格式：[指标名] [告警等级] [日期] EWMA值 = X（UCL = Y, LCL = Z）

    Args:
        alert: 告警对象
        use_color: 是否使用颜色
    """
    severity_color = _get_severity_color(alert.severity) if use_color else ""
    reset = Colors.RESET if use_color else ""
    severity_label = _get_severity_label(alert.severity)

    # 构建告警行
    date_str = _format_date(alert.date)

    if use_color:
        line = (
            f"{severity_color}[{alert.metric_name}]{reset} "
            f"{severity_color}[{severity_label}]{reset} "
            f"[{date_str}] "
            f"EWMA = {alert.ewma_value:.4f} "
            f"(UCL = {alert.ucl:.4f}, LCL = {alert.lcl:.4f})"
        )
    else:
        line = (
            f"[{alert.metric_name}] "
            f"[{severity_label}] "
            f"[{date_str}] "
            f"EWMA = {alert.ewma_value:.4f} "
            f"(UCL = {alert.ucl:.4f}, LCL = {alert.lcl:.4f})"
        )

    print(line)


def print_metric_summary(
    metric_result: SPCMetricResult,
    use_color: bool = True
) -> None:
    """
    打印单个指标的摘要信息

    Args:
        metric_result: 指标分析结果
        use_color: 是否使用颜色
    """
    if use_color:
        print(f"{Colors.CYAN}{Colors.BOLD}=== {metric_result.metric_name} ==={Colors.RESET}")
        print(f"  基线: μ = {metric_result.baseline.mean:.4f}, σ = {metric_result.baseline.std:.4f}")
        print(f"  控制限: UCL = {metric_result.control_limits.ucl:.4f}, LCL = {metric_result.control_limits.lcl:.4f}")
        print(f"  数据点数: {metric_result.n_data_points}, 分析窗口: {metric_result.analysis_window}")

        # 按严重程度统计告警
        critical_count = sum(1 for a in metric_result.alerts if a.severity == AlertSeverity.CRITICAL)
        warn_count = sum(1 for a in metric_result.alerts if a.severity == AlertSeverity.WARN)
        info_count = sum(1 for a in metric_result.alerts if a.severity == AlertSeverity.INFO)

        if critical_count > 0:
            print(f"  {Colors.RED}严重告警: {critical_count}{Colors.RESET}")
        if warn_count > 0:
            print(f"  {Colors.YELLOW}警告告警: {warn_count}{Colors.RESET}")
        if info_count > 0:
            print(f"  {Colors.BLUE}信息告警: {info_count}{Colors.RESET}")
        if not metric_result.alerts:
            print(f"  {Colors.GREEN}无告警{Colors.RESET}")
    else:
        print(f"=== {metric_result.metric_name} ===")
        print(f"  基线: μ = {metric_result.baseline.mean:.4f}, σ = {metric_result.baseline.std:.4f}")
        print(f"  控制限: UCL = {metric_result.control_limits.ucl:.4f}, LCL = {metric_result.control_limits.lcl:.4f}")
        print(f"  数据点数: {metric_result.n_data_points}, 分析窗口: {metric_result.analysis_window}")
        print(f"  告警数: {len(metric_result.alerts)} (CRITICAL: {sum(1 for a in metric_result.alerts if a.severity == AlertSeverity.CRITICAL)}, WARN: {sum(1 for a in metric_result.alerts if a.severity == AlertSeverity.WARN)}, INFO: {sum(1 for a in metric_result.alerts if a.severity == AlertSeverity.INFO)})")


def print_overall_summary(
    spc_result: SPCResult,
    use_color: bool = True
) -> None:
    """
    打印总体摘要信息

    Args:
        spc_result: SPC 分析结果
        use_color: 是否使用颜色
    """
    summary = spc_result.summary

    if use_color:
        print(f"\n{Colors.BOLD}{Colors.CYAN}{'=' * 50}{Colors.RESET}")
        print(f"{Colors.BOLD}{Colors.CYAN}SPC 分析摘要{Colors.RESET}")
        print(f"{Colors.CYAN}{'=' * 50}{Colors.RESET}")

        print(f"{Colors.WHITE}指标总数: {summary['total_metrics']}{Colors.RESET}")
        print(f"有告警指标数: {summary['metrics_with_alerts']}")
        print(f"告警总数: {summary['total_alerts']}")

        if summary['critical_alerts'] > 0:
            print(f"  {Colors.RED}严重告警 (CRITICAL): {summary['critical_alerts']}{Colors.RESET}")
        else:
            print(f"  严重告警 (CRITICAL): 0")

        if summary['warn_alerts'] > 0:
            print(f"  {Colors.YELLOW}警告告警 (WARN): {summary['warn_alerts']}{Colors.RESET}")
        else:
            print(f"  警告告警 (WARN): 0")

        if summary['info_alerts'] > 0:
            print(f"  {Colors.BLUE}信息告警 (INFO): {summary['info_alerts']}{Colors.RESET}")
        else:
            print(f"  信息告警 (INFO): 0")

        # 打印配置信息
        print(f"\n{Colors.DIM}配置: λ = {spc_result.config.lambda_}, k = {spc_result.config.k}{Colors.RESET}")
    else:
        print("\n" + "=" * 50)
        print("SPC 分析摘要")
        print("=" * 50)
        print(f"指标总数: {summary['total_metrics']}")
        print(f"有告警指标数: {summary['metrics_with_alerts']}")
        print(f"告警总数: {summary['total_alerts']}")
        print(f"  CRITICAL: {summary['critical_alerts']}")
        print(f"  WARN: {summary['warn_alerts']}")
        print(f"  INFO: {summary['info_alerts']}")
        print(f"\n配置: λ = {spc_result.config.lambda_}, k = {spc_result.config.k}")


def print_spacer(use_color: bool = True) -> None:
    """打印分隔线"""
    if use_color:
        print(f"{Colors.DIM}{'-' * 50}{Colors.RESET}")
    else:
        print("-" * 50)


def generate_cli_output(
    spc_result: SPCResult,
    mode: Union[str, OutputMode] = OutputMode.NORMAL,
    use_color: bool = True,
    show_summary: bool = True,
    show_metric_headers: bool = True
) -> None:
    """
    生成 CLI 彩色输出

    Args:
        spc_result: SPC 分析结果
        mode: 输出模式 ("concise", "normal", "detailed")
        use_color: 是否使用颜色（False 时自动禁用颜色）
        show_summary: 是否显示总体摘要
        show_metric_headers: 是否显示指标标题
    """
    # 如果不是 TTY，自动禁用颜色
    if not sys.stdout.isatty():
        use_color = False

    # 转换模式字符串
    if isinstance(mode, str):
        mode_map = {
            "concise": OutputMode.CONCISE,
            "normal": OutputMode.NORMAL,
            "detailed": OutputMode.DETAILED,
        }
        mode = mode_map.get(mode.lower(), OutputMode.NORMAL)

    # 显示总体摘要
    if show_summary:
        print_overall_summary(spc_result, use_color)
        print()

    # 遍历每个指标
    for metric_name, metric_result in spc_result.metrics.items():
        # 显示指标标题
        if show_metric_headers:
            print_metric_summary(metric_result, use_color)

        # 获取需要显示的告警
        alerts_to_show = [a for a in metric_result.alerts if _should_show_alert(a, mode)]

        if alerts_to_show:
            # 按日期排序（从新到旧）
            sorted_alerts = sorted(alerts_to_show, key=lambda a: str(a.date), reverse=True)

            print(f"\n{Colors.BOLD}告警列表 ({len(sorted_alerts)} 条):{Colors.RESET}" if use_color else f"\n告警列表 ({len(sorted_alerts)} 条):")

            for alert in sorted_alerts:
                print_alert(alert, use_color)
        else:
            no_alerts_msg = f"\n{Colors.GREEN}无符合当前模式显示条件的告警{Colors.RESET}" if use_color else "\n无符合当前模式显示条件的告警"
            print(no_alerts_msg)

        print_spacer(use_color)


class CLIOutput:
    """CLI 输出器类"""

    def __init__(
        self,
        mode: Union[str, OutputMode] = OutputMode.NORMAL,
        use_color: bool = True,
        show_summary: bool = True,
        show_metric_headers: bool = True
    ):
        """
        初始化 CLIOutput

        Args:
            mode: 输出模式 ("concise", "normal", "detailed")
            use_color: 是否使用颜色
            show_summary: 是否显示总体摘要
            show_metric_headers: 是否显示指标标题
        """
        self.mode = mode
        self.use_color = use_color
        self.show_summary = show_summary
        self.show_metric_headers = show_metric_headers

        # 转换模式字符串
        if isinstance(mode, str):
            mode_map = {
                "concise": OutputMode.CONCISE,
                "normal": OutputMode.NORMAL,
                "detailed": OutputMode.DETAILED,
            }
            self.mode = mode_map.get(mode.lower(), OutputMode.NORMAL)

    def print(self, spc_result: SPCResult) -> None:
        """打印 SPC 分析结果"""
        generate_cli_output(
            spc_result,
            mode=self.mode,
            use_color=self.use_color,
            show_summary=self.show_summary,
            show_metric_headers=self.show_metric_headers
        )

    @staticmethod
    def print_alert(alert: Alert, use_color: bool = True) -> None:
        """打印单个告警"""
        print_alert(alert, use_color)

    @staticmethod
    def print_metric_summary(metric_result: SPCMetricResult, use_color: bool = True) -> None:
        """打印指标摘要"""
        print_metric_summary(metric_result, use_color)

    @staticmethod
    def print_overall_summary(spc_result: SPCResult, use_color: bool = True) -> None:
        """打印总体摘要"""
        print_overall_summary(spc_result, use_color)


if __name__ == "__main__":
    # 演示：使用模拟数据生成 CLI 输出
    import sys
    import numpy as np
    import pandas as pd
    from pathlib import Path

    # 添加 src/python 到路径
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

    from src.python.spc.spc_engine import run_spc

    # 创建模拟数据
    np.random.seed(42)
    dates = pd.date_range("2023-01-01", periods=24, freq="MS")
    values = np.random.normal(50.0, 5.0, 24).tolist()

    # 添加异常点
    values[20] = 75.0  # 超出 UCL
    values[10] = 35.0  # 超出 LCL

    df = pd.DataFrame({
        "metric_name": "测试指标",
        "date": dates,
        "value": values
    })

    # 运行 SPC 分析
    print("运行 SPC 分析...")
    result = run_spc(df)

    # 演示不同模式
    print("\n" + "=" * 60)
    print("详细模式 (DETAILED):")
    print("=" * 60)
    generate_cli_output(result, mode=OutputMode.DETAILED, use_color=True)

    print("\n" + "=" * 60)
    print("普通模式 (NORMAL):")
    print("=" * 60)
    generate_cli_output(result, mode=OutputMode.NORMAL, use_color=True)

    print("\n" + "=" * 60)
    print("简洁模式 (CONCISE):")
    print("=" * 60)
    generate_cli_output(result, mode=OutputMode.CONCISE, use_color=True)

    print("\n" + "=" * 60)
    print("无颜色模式:")
    print("=" * 60)
    generate_cli_output(result, mode=OutputMode.NORMAL, use_color=False)