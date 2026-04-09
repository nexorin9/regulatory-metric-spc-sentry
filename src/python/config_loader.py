"""
Config Loader Module - YAML 配置化告警规则支持
支持从 YAML 文件加载 SPC 参数、告警规则配置、指标别名、特殊事件标注
"""

import yaml
from pathlib import Path
from typing import Optional, Dict, Any, List

from .spc.rules import RuleConfig
from .spc.control_limits import SpecialEvent
from .spc.spc_engine import SPCConfig


def load_yaml_config(config_path: str) -> Dict[str, Any]:
    """
    从 YAML 文件加载配置

    Args:
        config_path: 配置文件路径

    Returns:
        dict: 配置字典

    Raises:
        FileNotFoundError: 配置文件不存在
        yaml.YAMLError: YAML 解析错误
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _parse_rule_config(config_dict: Dict[str, Any]) -> RuleConfig:
    """
    解析告警规则配置

    Args:
        config_dict: 规则配置字典

    Returns:
        RuleConfig: 规则配置对象
    """
    return RuleConfig(
        point_outside_enabled=config_dict.get("point_outside_enabled", True),
        run_enabled=config_dict.get("run_enabled", True),
        run_n=config_dict.get("run_n", 8),
        trend_enabled=config_dict.get("trend_enabled", True),
        trend_n=config_dict.get("trend_n", 6),
        double_trend_enabled=config_dict.get("double_trend_enabled", True),
        double_trend_n=config_dict.get("double_trend_n", 4),
        critical_std_multiplier=config_dict.get("critical_std_multiplier", 2.0),
    )


def _parse_special_events(events_list: List[Dict[str, Any]]) -> List[SpecialEvent]:
    """
    解析特殊事件列表

    Args:
        events_list: 特殊事件字典列表

    Returns:
        List[SpecialEvent]: 特殊事件对象列表
    """
    events = []
    for event_dict in events_list:
        events.append(SpecialEvent(
            name=event_dict.get("name", "未命名事件"),
            start_date=event_dict.get("start_date", ""),
            end_date=event_dict.get("end_date", ""),
            放宽倍数=event_dict.get("放宽倍数", event_dict.get("relaxation_factor", 1.5)),
        ))
    return events


def _parse_spc_config(config_dict: Dict[str, Any]) -> SPCConfig:
    """
    解析 SPC 配置

    Args:
        config_dict: SPC 配置字典

    Returns:
        SPCConfig: SPC 配置对象
    """
    # 解析规则配置
    rule_config = None
    if "rules" in config_dict:
        rule_config = _parse_rule_config(config_dict["rules"])

    # 解析特殊事件
    special_events = None
    if "special_events" in config_dict and config_dict["special_events"]:
        special_events = _parse_special_events(config_dict["special_events"])

    return SPCConfig(
        lambda_=config_dict.get("lambda_", config_dict.get("lambda", 0.3)),
        k=config_dict.get("k", 3.0),
        window_size=config_dict.get("window_size", 0),
        ddof=config_dict.get("ddof", 1),
        special_events=special_events,
        rule_config=rule_config,
    )


def build_spc_config_from_yaml(
    config_path: str,
    cli_lambda: Optional[float] = None,
    cli_k: Optional[float] = None,
    cli_window_size: Optional[int] = None,
) -> SPCConfig:
    """
    从 YAML 文件构建 SPC 配置，命令行参数优先

    Args:
        config_path: YAML 配置文件路径
        cli_lambda: 命令行指定的 λ，若不为 None 则覆盖配置文件
        cli_k: 命令行指定的 k，若不为 None 则覆盖配置文件
        cli_window_size: 命令行指定的 window_size，若不为 None 则覆盖配置文件

    Returns:
        SPCConfig: SPC 配置对象
    """
    config_dict = load_yaml_config(config_path)

    # 解析基础配置
    spc_config = _parse_spc_config(config_dict)

    # 命令行参数覆盖配置文件
    if cli_lambda is not None:
        spc_config.lambda_ = cli_lambda
    if cli_k is not None:
        spc_config.k = cli_k
    if cli_window_size is not None:
        spc_config.window_size = cli_window_size

    return spc_config


def get_metric_aliases(config_dict: Dict[str, Any]) -> Dict[str, str]:
    """
    获取指标别名映射（别名 -> 正式名称）

    Args:
        config_dict: 配置字典

    Returns:
        Dict[str, str]: 别名到正式名称的映射
    """
    aliases = {}
    if "metric_aliases" in config_dict:
        for alias, official in config_dict["metric_aliases"].items():
            aliases[str(alias)] = str(official)
    return aliases


def get_config_summary(config_dict: Dict[str, Any]) -> str:
    """
    获取配置摘要信息（用于 --verbose 输出）

    Args:
        config_dict: 配置字典

    Returns:
        str: 配置摘要字符串
    """
    lines = []

    # SPC 参数
    if "lambda_" in config_dict or "lambda" in config_dict:
        lines.append(f"  λ (lambda): {config_dict.get('lambda_', config_dict.get('lambda', 0.3))}")
    if "k" in config_dict:
        lines.append(f"  k: {config_dict['k']}")
    if "window_size" in config_dict:
        lines.append(f"  window_size: {config_dict['window_size']}")
    if "ddof" in config_dict:
        lines.append(f"  ddof: {config_dict['ddof']}")

    # 规则配置
    if "rules" in config_dict:
        rules = config_dict["rules"]
        lines.append("  规则配置:")
        lines.append(f"    point_outside: {rules.get('point_outside_enabled', True)}")
        lines.append(f"    run_n: {rules.get('run_n', 8)}")
        lines.append(f"    trend_n: {rules.get('trend_n', 6)}")
        lines.append(f"    double_trend_n: {rules.get('double_trend_n', 4)}")

    # 特殊事件
    if "special_events" in config_dict and config_dict["special_events"]:
        lines.append(f"  特殊事件: {len(config_dict['special_events'])} 个")
        for event in config_dict["special_events"]:
            lines.append(f"    - {event.get('name', '未命名')}: {event.get('start_date')} ~ {event.get('end_date')} (放宽 {event.get('放宽倍数', 1.5)} 倍)")

    # 指标别名
    if "metric_aliases" in config_dict:
        alias_count = len(config_dict["metric_aliases"])
        lines.append(f"  指标别名: {alias_count} 个")

    return "\n".join(lines) if lines else "  (无额外配置)"


if __name__ == "__main__":
    # 演示：加载示例配置
    import sys

    example_paths = [
        Path(__file__).parent.parent.parent / "config.example.yaml",
        Path(__file__).parent.parent.parent / "config.yaml",
    ]

    for path in example_paths:
        if path.exists():
            print(f"加载配置文件: {path}")
            config_dict = load_yaml_config(str(path))
            print(f"\n配置摘要:\n{get_config_summary(config_dict)}")
            print(f"\n完整配置:\n{yaml.dump(config_dict, allow_unicode=True, indent=2)}")

            # 解析为 SPCConfig
            spc_config = _parse_spc_config(config_dict)
            print(f"\nSPCConfig 对象:")
            print(f"  lambda_: {spc_config.lambda_}")
            print(f"  k: {spc_config.k}")
            print(f"  window_size: {spc_config.window_size}")
            print(f"  ddof: {spc_config.ddof}")
            if spc_config.rule_config:
                print(f"  rule_config.run_n: {spc_config.rule_config.run_n}")
            if spc_config.special_events:
                print(f"  special_events: {[e.name for e in spc_config.special_events]}")
            break
    else:
        print("未找到配置文件示例")
        print("当前路径:", Path(__file__).parent)
