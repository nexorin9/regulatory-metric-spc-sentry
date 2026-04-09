"""
HTML Reporter Module - HTML 控制图生成器
输出带交互功能的控制图（折线图 + UCL/LCL 线 + 告警点高亮），嵌入 Chart.js
"""

import json
import math
from datetime import datetime
from typing import Optional, Dict, Any, Union, List
from pathlib import Path

from ..spc.spc_engine import SPCResult


def _sanitize_value(value: Any) -> Any:
    """清理值中的 NaN、Infinity 等无效值"""
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    elif isinstance(value, dict):
        return {k: _sanitize_value(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    return value


def _convert_numpy_types(obj: Any) -> Any:
    """递归转换 numpy 类型为 Python 原生类型"""
    import numpy as np
    import pandas as pd

    if isinstance(obj, dict):
        return {k: _convert_numpy_types(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_convert_numpy_types(item) for item in obj]
    elif isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        float_val = float(obj)
        if math.isnan(float_val) or math.isinf(float_val):
            return None
        return float_val
    elif isinstance(obj, np.ndarray):
        return [_convert_numpy_types(item) for item in obj.tolist()]
    elif isinstance(obj, pd.Timestamp):
        return str(obj)
    return obj


def _escape_js_string(s: Any) -> str:
    """转义 JavaScript 字符串中的特殊字符"""
    if s is None:
        return ""
    s = str(s)
    s = s.replace("\\", "\\\\")
    s = s.replace("'", "\\'")
    s = s.replace("\n", "\\n")
    s = s.replace("\r", "\\r")
    s = s.replace("<", "\\u003c")
    s = s.replace(">", "\\u003e")
    return s


def _get_alert_point_indices(
    alerts: List[Dict],
    dates: List[str]
) -> Dict[int, Dict]:
    """
    获取告警点索引和详情

    Args:
        alerts: 告警列表
        dates: 日期列表

    Returns:
        {index: alert_info} 的字典
    """
    alert_map = {}
    for alert in alerts:
        date_str = str(alert.get("date", ""))
        try:
            idx = dates.index(date_str)
            alert_map[idx] = alert
        except ValueError:
            # 日期不在列表中，尝试模糊匹配
            for i, d in enumerate(dates):
                if date_str.startswith(str(d)[:10]) or str(d).startswith(date_str[:10]):
                    alert_map[i] = alert
                    break
    return alert_map


def _generate_single_chart(
    metric_name: str,
    metric_data: Dict,
    alert_map: Dict[int, Dict],
    chart_id: int
) -> str:
    """
    生成单个指标的控制图 HTML

    Args:
        metric_name: 指标名称
        metric_data: 指标数据字典
        alert_map: 告警点索引映射
        chart_id: 图表 ID

    Returns:
        HTML 字符串
    """
    # 提取数据
    dates = metric_data.get("ewma", {}).get("dates", [])
    ewma_values = metric_data.get("ewma", {}).get("ewma_values", [])
    original_values = metric_data.get("ewma", {}).get("original_values", [])
    ucl = metric_data.get("adjusted_limits", {}).get("adjusted_ucl", 0)
    lcl = metric_data.get("adjusted_limits", {}).get("adjusted_lcl", 0)
    center_line = metric_data.get("control_limits", {}).get("center_line", 0)

    # 转义指标名用于 JS
    safe_metric_name = _escape_js_string(metric_name)

    # 构建 Chart.js 数据集
    # EWMA 折线数据
    ewma_js_values = ", ".join([str(v) if v is not None else "null" for v in ewma_values])
    original_js_values = ", ".join([str(v) if v is not None else "null" for v in original_values])
    dates_js = ", ".join([f"'{_escape_js_string(d)}'" for d in dates])

    # 告警点的高亮数据（与其他点分开数据集实现高亮）
    alert_ewma_values = ["null"] * len(dates)
    alert_original_values = ["null"] * len(dates)
    alert_dates = ["null"] * len(dates)

    for idx, alert_info in alert_map.items():
        if idx < len(ewma_values):
            alert_ewma_values[idx] = str(ewma_values[idx]) if ewma_values[idx] is not None else "null"
        if idx < len(original_values):
            alert_original_values[idx] = str(original_values[idx]) if original_values[idx] is not None else "null"
        if idx < len(dates):
            alert_dates[idx] = f"'{_escape_js_string(dates[idx])}'"

    # UCL/LCL 平行线数据
    ucl_line = ", ".join([str(ucl)] * len(dates))
    lcl_line = ", ".join([str(lcl)] * len(dates))
    cl_line = ", ".join([str(center_line)] * len(dates))

    # 基线参数
    baseline = metric_data.get("baseline", {})
    mean = baseline.get("mean", 0)
    std = baseline.get("std", 0)

    html = f'''
        <div id="chart-{chart_id}" class="chart-panel" style="display: {'block' if chart_id == 0 else 'none'};">
            <h4 style="margin-bottom: 16px; color: #333;">{_escape_js_string(metric_name)}</h4>
            <div class="metric-params">
                <div class="param"><strong>均值 (μ):</strong> {mean:.4f}</div>
                <div class="param"><strong>标准差 (σ):</strong> {std:.4f}</div>
                <div class="param"><strong>UCL:</strong> {ucl:.4f}</div>
                <div class="param"><strong>CL:</strong> {center_line:.4f}</div>
                <div class="param"><strong>LCL:</strong> {lcl:.4f}</div>
            </div>
            <div class="chart-wrapper">
                <canvas id="canvas-{chart_id}"></canvas>
            </div>
            <script>
                (function() {{
                    const ctx{chart_id} = document.getElementById('canvas-{chart_id}').getContext('2d');

                    // 数据准备
                    const labels{chart_id} = [{dates_js}];
                    const ewmaData{chart_id} = [{ewma_js_values}];
                    const originalData{chart_id} = [{original_js_values}];
                    const uclData{chart_id} = [{ucl_line}];
                    const lclData{chart_id} = [{lcl_line}];
                    const clData{chart_id} = [{cl_line}];

                    // 告警点
                    const alertEwma{chart_id} = [{", ".join(alert_ewma_values)}];
                    const alertOriginal{chart_id} = [{", ".join(alert_original_values)}];
                    const alertLabels{chart_id} = [{", ".join(alert_dates)}];

                    const alertPoints{chart_id} = [];
                    for (let i = 0; i < alertEwma{chart_id}.length; i++) {{
                        if (alertEwma{chart_id}[i] !== null) {{
                            alertPoints{chart_id}.push({{
                                x: labels{chart_id}[i],
                                y: alertEwma{chart_id}[i]
                            }});
                        }}
                    }}

                    // 构建 datasets
                    const datasets{chart_id} = [
                        {{
                            label: 'EWMA',
                            data: ewmaData{chart_id},
                            borderColor: '#667eea',
                            backgroundColor: 'rgba(102, 126, 234, 0.1)',
                            borderWidth: 2,
                            fill: false,
                            tension: 0.1,
                            pointRadius: 3,
                            pointHoverRadius: 6,
                        }},
                        {{
                            label: '原始值',
                            data: originalData{chart_id},
                            borderColor: '#a0a0a0',
                            backgroundColor: 'transparent',
                            borderWidth: 1,
                            borderDash: [5, 5],
                            fill: false,
                            tension: 0.1,
                            pointRadius: 2,
                            pointHoverRadius: 4,
                        }},
                        {{
                            label: 'UCL ({ucl:.2f})',
                            data: uclData{chart_id},
                            borderColor: '#e74c3c',
                            backgroundColor: 'transparent',
                            borderWidth: 2,
                            borderDash: [],
                            fill: false,
                            pointRadius: 0,
                        }},
                        {{
                            label: 'Center Line ({center_line:.2f})',
                            data: clData{chart_id},
                            borderColor: '#27ae60',
                            backgroundColor: 'transparent',
                            borderWidth: 1,
                            borderDash: [8, 4],
                            fill: false,
                            pointRadius: 0,
                        }},
                        {{
                            label: 'LCL ({lcl:.2f})',
                            data: lclData{chart_id},
                            borderColor: '#e74c3c',
                            backgroundColor: 'transparent',
                            borderWidth: 2,
                            borderDash: [],
                            fill: false,
                            pointRadius: 0,
                        }},
                        {{
                            label: '告警点',
                            data: alertPoints{chart_id},
                            borderColor: '#e74c3c',
                            backgroundColor: '#e74c3c',
                            borderWidth: 2,
                            pointRadius: 8,
                            pointHoverRadius: 10,
                            pointStyle: 'circle',
                            showLine: false,
                        }}
                    ];

                    // 创建图表
                    new Chart(ctx{chart_id}, {{
                        type: 'line',
                        data: {{
                            labels: labels{chart_id},
                            datasets: datasets{chart_id}
                        }},
                        options: {{
                            responsive: true,
                            maintainAspectRatio: false,
                            interaction: {{
                                mode: 'index',
                                intersect: false,
                            }},
                            plugins: {{
                                legend: {{
                                    position: 'top',
                                    labels: {{
                                        usePointStyle: true,
                                        padding: 20,
                                        font: {{ size: 12 }}
                                    }}
                                }},
                                tooltip: {{
                                    callbacks: {{
                                        title: function(context) {{
                                            return context[0].label;
                                        }},
                                        label: function(context) {{
                                            const idx = context.dataIndex;
                                            const alertKey = 'ewma';
                                            let label = context.dataset.label + ': ' + context.parsed.y.toFixed(4);

                                            // 检查是否有告警
                                            for (let i = 0; i < alertPoints{chart_id}.length; i++) {{
                                                if (alertPoints{chart_id}[i].x === context.label) {{
                                                    label += ' ⚠️ 告警';
                                                    break;
                                                }}
                                            }}
                                            return label;
                                        }}
                                    }}
                                }}
                            }},
                            scales: {{
                                x: {{
                                    display: true,
                                    title: {{
                                        display: true,
                                        text: '日期'
                                    }},
                                    ticks: {{
                                        maxRotation: 45,
                                        minRotation: 45,
                                        autoSkip: true,
                                        maxTicksLimit: 12
                                    }}
                                }},
                                y: {{
                                    display: true,
                                    title: {{
                                        display: true,
                                        text: '{_escape_js_string(metric_name)}'
                                    }}
                                }}
                            }}
                        }}
                    }});
                }})();
            </script>
        </div>
    '''
    return html


def _generate_alert_table(spc_result: SPCResult, report_data: Dict) -> str:
    """
    生成告警表格 HTML

    Args:
        spc_result: SPC 结果对象
        report_data: 报告数据字典

    Returns:
        HTML 字符串
    """
    all_alerts = []
    for metric_name, metric_data in report_data.get("metrics", {}).items():
        for alert in metric_data.get("alerts", []):
            all_alerts.append({
                "metric": metric_name,
                "date": alert.get("date", ""),
                "severity": alert.get("severity", "INFO"),
                "alert_type": alert.get("alert_type", ""),
                "ewma_value": alert.get("ewma_value", ""),
                "message": alert.get("message", "")
            })

    if not all_alerts:
        return '<div class="no-alerts">暂无告警</div>'

    # 按严重程度排序
    severity_order = {"CRITICAL": 0, "WARN": 1, "INFO": 2}
    all_alerts.sort(key=lambda x: severity_order.get(x["severity"], 3))

    rows = []
    for alert in all_alerts:
        severity = alert["severity"]
        badge_class = severity.lower()
        ewma_str = f'{alert["ewma_value"]:.4f}' if isinstance(alert["ewma_value"], (int, float)) else str(alert["ewma_value"])
        rows.append(f'''
            <tr>
                <td>{_escape_js_string(alert["metric"])}</td>
                <td><span class="badge {badge_class}">{_escape_js_string(severity)}</span></td>
                <td>{_escape_js_string(alert["date"])}</td>
                <td>{_escape_js_string(alert["alert_type"])}</td>
                <td>{ewma_str}</td>
                <td>{_escape_js_string(alert["message"])}</td>
            </tr>
        ''')

    return f'''
        <table class="alert-table">
            <thead>
                <tr>
                    <th>指标</th>
                    <th>等级</th>
                    <th>日期</th>
                    <th>类型</th>
                    <th>EWMA值</th>
                    <th>说明</th>
                </tr>
            </thead>
            <tbody>
                {"".join(rows)}
            </tbody>
        </table>
    '''


def generate_report(
    spc_result: SPCResult,
    template_path: Optional[Union[str, Path]] = None
) -> str:
    """
    生成 HTML 报告字符串

    Args:
        spc_result: SPC 分析结果
        template_path: HTML 模板路径，若为 None 则使用内置模板

    Returns:
        str: HTML 报告字符串
    """
    # 转换为字典
    report_data = spc_result.to_dict()
    report_data = _convert_numpy_types(report_data)
    report_data = _sanitize_value(report_data)

    # 如果没有提供模板路径，使用默认内置模板
    if template_path is None:
        template_path = Path(__file__).parent.parent.parent.parent / "templates" / "control_chart.html"
    else:
        template_path = Path(template_path)

    # 读取模板
    if template_path.exists():
        with open(template_path, "r", encoding="utf-8") as f:
            template = f.read()
    else:
        raise FileNotFoundError(f"模板文件不存在: {template_path}")

    # 准备数据
    metrics = report_data.get("metrics", {})
    config = report_data.get("config", {})
    summary = report_data.get("summary", {})

    # 汇总信息
    critical_count = summary.get("critical_alerts", 0)
    warn_count = summary.get("warn_alerts", 0)
    info_count = summary.get("info_alerts", 0)
    total_data_points = sum(
        m.get("n_data_points", 0) for m in metrics.values()
    )

    # 指标名称列表
    metric_names = list(metrics.keys())
    metric_count = len(metric_names)

    # 生成 Tab 按钮
    tab_buttons = []
    for i, name in enumerate(metric_names):
        active = "active" if i == 0 else ""
        tab_buttons.append(
            f'<button class="tab {active}" onclick="showChart({i})">{_escape_js_string(name)}</button>'
        )
    tab_buttons_html = "\n        ".join(tab_buttons)

    # 生成每个指标的控制图
    chart_content = []
    for i, (metric_name, metric_data) in enumerate(metrics.items()):
        # 获取告警点
        alerts = metric_data.get("alerts", [])
        dates = metric_data.get("ewma", {}).get("dates", [])
        alert_map = _get_alert_point_indices(alerts, dates)
        chart_html = _generate_single_chart(metric_name, metric_data, alert_map, i)
        chart_content.append(chart_html)
    chart_content_html = "\n        ".join(chart_content)

    # 生成告警表格
    alert_table_html = _generate_alert_table(spc_result, report_data)

    # 替换模板变量
    html = template
    html = html.replace("{{title}}", "卫健委上报指标 SPC 控制图分析报告")
    html = html.replace("{{generated_at}}", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    html = html.replace("{{metric_count}}", str(metric_count))
    html = html.replace("{{lambda_param}}", str(config.get("lambda_", 0.3)))
    html = html.replace("{{k_param}}", str(config.get("k", 3.0)))
    html = html.replace("{{critical_count}}", str(critical_count))
    html = html.replace("{{warn_count}}", str(warn_count))
    html = html.replace("{{info_count}}", str(info_count))
    html = html.replace("{{total_data_points}}", str(total_data_points))
    html = html.replace("{{tab_buttons}}", tab_buttons_html)
    html = html.replace("{{chart_content}}", chart_content_html)
    html = html.replace("{{alert_table}}", alert_table_html)

    return html


def write_report(
    spc_result: SPCResult,
    output_path: Union[str, Path],
    template_path: Optional[Union[str, Path]] = None
) -> None:
    """
    将 HTML 报告写入文件

    Args:
        spc_result: SPC 分析结果
        output_path: 输出文件路径
        template_path: HTML 模板路径
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    html_content = generate_report(spc_result, template_path)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)


class HTMLReporter:
    """HTML 报告生成器类"""

    def __init__(self, template_path: Optional[Union[str, Path]] = None):
        """
        初始化 HTMLReporter

        Args:
            template_path: HTML 模板路径
        """
        self.template_path = template_path

    def generate(self, spc_result: SPCResult) -> str:
        """生成 HTML 报告字符串"""
        return generate_report(spc_result, self.template_path)

    def write(self, spc_result: SPCResult, output_path: Union[str, Path]) -> None:
        """写入 HTML 报告到文件"""
        write_report(spc_result, output_path, self.template_path)


if __name__ == "__main__":
    # 演示：使用模拟数据生成 HTML 报告
    import sys
    import numpy as np
    import pandas as pd

    # 添加 src/python 到路径
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

    from src.python.spc.spc_engine import run_spc

    # 创建模拟数据
    np.random.seed(42)
    dates = pd.date_range("2023-01-01", periods=24, freq="MS")

    # 剖宫产率
    values1 = np.random.normal(50.0, 5.0, 24).tolist()
    values1[10] = 68.0  # 异常点

    # 抗菌药物使用强度
    values2 = np.random.normal(40.0, 3.0, 24).tolist()
    values2[15] = 55.0  # 异常点

    df1 = pd.DataFrame({
        "metric_name": "剖宫产率",
        "date": dates,
        "value": values1
    })

    df2 = pd.DataFrame({
        "metric_name": "抗菌药物使用强度",
        "date": dates,
        "value": values2
    })

    df = pd.concat([df1, df2], ignore_index=True)

    # 运行 SPC 分析
    print("运行 SPC 分析...")
    result = run_spc(df)
    print(f"分析完成: {result.summary['total_metrics']} 个指标, {result.summary['total_alerts']} 个告警")

    # 生成 HTML 报告
    print("\n生成 HTML 报告...")
    reporter = HTMLReporter()
    html_content = reporter.generate(result)
    print(f"HTML 长度: {len(html_content)} 字符")

    # 写入文件演示
    output_path = Path(__file__).parent.parent.parent.parent / "data" / "output" / "demo_report.html"
    print(f"\n写入文件: {output_path}")
    reporter.write(result, output_path)
    print("完成!")