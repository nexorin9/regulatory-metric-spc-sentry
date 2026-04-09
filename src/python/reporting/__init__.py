"""报告生成器 - JSON/HTML/CLI 输出"""

from .json_reporter import JSONReporter, generate_report, write_report, print_report
from .html_reporter import generate_report as generate_html_report, write_report as write_html_report, HTMLReporter
from .cli_output import CLIOutput, Colors, OutputMode, print_alert, print_metric_summary, print_overall_summary, generate_cli_output

__all__ = [
    "JSONReporter",
    "generate_report",
    "write_report",
    "print_report",
    "HTMLReporter",
    "generate_html_report",
    "write_html_report",
    "CLIOutput",
    "Colors",
    "OutputMode",
    "print_alert",
    "print_metric_summary",
    "print_overall_summary",
    "generate_cli_output",
]
