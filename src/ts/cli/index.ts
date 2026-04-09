#!/usr/bin/env node

import { Command } from 'commander';
import { spawn, execSync } from 'child_process';
import * as fs from 'fs';
import * as path from 'path';

// ANSI color codes
const colors = {
  reset: '\x1b[0m',
  bold: '\x1b[1m',
  // Severity colors
  info: '\x1b[34m',      // Blue
  infoBold: '\x1b[1m\x1b[34m',
  warn: '\x1b[33m',      // Yellow
  warnBold: '\x1b[1m\x1b[33m',
  critical: '\x1b[31m',   // Red
  criticalBold: '\x1b[1m\x1b[31m',
  // Meta colors
  metric: '\x1b[36m',     // Cyan
  dim: '\x1b[2m',
  white: '\x1b[37m',
};

interface Alert {
  alert_type: string;
  severity: string;
  metric_name: string;
  date: string;
  ewma_value: number;
  ucl?: number;
  lcl?: number;
  message?: string;
}

interface SPCResult {
  metrics: Array<{
    metric_name: string;
    baseline: { mean: number; std: number; window_size: number };
    ewma_series: Array<{ date: string; ewma: number; actual: number }>;
    control_limits: { ucl: number; lcl: number };
    alerts: Alert[];
  }>;
  summary: {
    total_alerts: number;
    by_severity: { CRITICAL: number; WARN: number; INFO: number };
  };
  metadata: {
    generated_at: string;
    generator: string;
  };
}

function colorizeSeverity(severity: string, text: string, bold = false): string {
  const c = bold ? colors.bold : '';
  switch (severity.toUpperCase()) {
    case 'CRITICAL':
      return `${colors.criticalBold}${text}${colors.reset}`;
    case 'WARN':
      return `${colors.warnBold}${text}${colors.reset}`;
    case 'INFO':
      return `${colors.infoBold}${text}${colors.reset}`;
    default:
      return `${c}${colors.white}${text}${colors.reset}`;
  }
}

function colorizeMetric(text: string): string {
  return `${colors.metric}${text}${colors.reset}`;
}

function formatCliOutput(result: SPCResult, verbose = false): void {
  const { metrics, summary } = result;

  console.log(`\n${colors.bold}=== SPC 告警分析报告 ===${colors.reset}`);
  console.log(`${colors.dim}生成时间: ${result.metadata.generated_at}${colors.reset}\n`);

  // Summary
  console.log(`${colors.bold}汇总:${colors.reset}`);
  console.log(`  总告警数: ${colorizeMetric(summary.total_alerts.toString())}`);
  console.log(`  ${colorizeSeverity('CRITICAL', `CRITICAL: ${summary.by_severity.CRITICAL}`)}`);
  console.log(`  ${colorizeSeverity('WARN', `WARN: ${summary.by_severity.WARN}`)}`);
  console.log(`  ${colorizeSeverity('INFO', `INFO: ${summary.by_severity.INFO}`)}`);
  console.log('');

  // Per-metric details
  for (const metric of metrics) {
    console.log(`${colors.bold}--- ${colorizeMetric(metric.metric_name)} ---${colors.reset}`);
    console.log(
      `  基线: μ=${metric.baseline.mean.toFixed(2)}, σ=${metric.baseline.std.toFixed(2)}, 窗口=${metric.baseline.window_size}`
    );
    console.log(
      `  控制限: UCL=${metric.control_limits.ucl.toFixed(2)}, LCL=${metric.control_limits.lcl.toFixed(2)}`
    );

    if (metric.alerts.length === 0) {
      console.log(`  ${colors.dim}无告警${colors.reset}`);
    } else {
      if (verbose) {
        console.log(`  ${colors.bold}告警列表:${colors.reset}`);
        for (const alert of metric.alerts) {
          const sevTag = colorizeSeverity(alert.severity, `[${alert.severity}]`);
          const metricTag = colorizeMetric(alert.metric_name);
          const dateStr = alert.date;
          const ewmaStr = alert.ewma_value.toFixed(4);
          const uclStr = alert.ucl?.toFixed(2) ?? 'N/A';
          const lclStr = alert.lcl?.toFixed(2) ?? 'N/A';

          console.log(
            `  ${sevTag} ${metricTag} ${dateStr}  EWMA=${ewmaStr} (UCL=${uclStr} LCL=${lclStr})`
          );
          if (alert.message) {
            console.log(`    ${colors.dim}${alert.message}${colors.reset}`);
          }
        }
      } else {
        // Concise: show top alerts per metric
        const criticalAlerts = metric.alerts.filter(a => a.severity === 'CRITICAL');
        const warnAlerts = metric.alerts.filter(a => a.severity === 'WARN');
        const infoAlerts = metric.alerts.filter(a => a.severity === 'INFO');

        if (criticalAlerts.length > 0) {
          console.log(
            `  ${colorizeSeverity('CRITICAL', `CRITICAL ×${criticalAlerts.length}`)} ${colorizeMetric(metric.metric_name)}`
          );
        }
        if (warnAlerts.length > 0) {
          console.log(
            `  ${colorizeSeverity('WARN', `WARN ×${warnAlerts.length}`)} ${colorizeMetric(metric.metric_name)}`
          );
        }
        if (infoAlerts.length > 0) {
          console.log(
            `  ${colorizeSeverity('INFO', `INFO ×${infoAlerts.length}`)} ${colorizeMetric(metric.metric_name)}`
          );
        }
      }
    }
    console.log('');
  }
}

function openInBrowser(filePath: string): void {
  const url = `file://${path.resolve(filePath)}`;
  const platform = process.platform;

  try {
    if (platform === 'win32') {
      execSync(`start "" "${url}"`, { stdio: 'ignore' });
    } else if (platform === 'darwin') {
      execSync(`open "${url}"`, { stdio: 'ignore' });
    } else {
      execSync(`xdg-open "${url}"`, { stdio: 'ignore' });
    }
    console.log(`${colors.dim}已在浏览器中打开: ${filePath}${colors.reset}`);
  } catch {
    console.warn(`${colors.dim}无法自动打开浏览器，请手动打开: ${url}${colors.reset}`);
  }
}

function checkPythonInstalled(): boolean {
  try {
    execSync('python --version', { stdio: 'ignore' });
    return true;
  } catch {
    try {
      execSync('python3 --version', { stdio: 'ignore' });
      return true;
    } catch {
      return false;
    }
  }
}

function checkPythonPackages(pythonPath = 'python'): boolean {
  const requiredPackages = ['pandas', 'openpyxl'];
  for (const pkg of requiredPackages) {
    try {
      execSync(`${pythonPath} -c "import ${pkg}"`, { stdio: 'ignore' });
    } catch {
      console.error(
        `${colors.critical}错误: Python 包 "${pkg}" 未安装。请运行: pip install -r requirements.txt${colors.reset}`
      );
      return false;
    }
  }
  return true;
}

function runPythonAnalysis(
  args: string[],
  pythonPath = 'python',
  timeoutMs = 60000
): Promise<string> {
  return new Promise((resolve, reject) => {
    console.error(`${colors.dim}[DEBUG] 调用 Python: ${pythonPath} -m src.python.main ${args.join(' ')}${colors.reset}`);

    let killed = false;
    const timer = setTimeout(() => {
      killed = true;
      proc.kill('SIGTERM');
      reject(new Error(`分析超时（${timeoutMs / 1000}秒），请检查数据或增大超时时间（--timeout）`));
    }, timeoutMs);

    const proc = spawn(pythonPath, ['-m', 'src.python.main', ...args], {
      stdio: ['ignore', 'pipe', 'pipe'],
    });

    let stdout = '';
    let stderr = '';

    proc.stdout?.on('data', (data: Buffer) => {
      stdout += data.toString();
    });

    proc.stderr?.on('data', (data: Buffer) => {
      stderr += data.toString();
    });

    proc.on('error', (err) => {
      clearTimeout(timer);
      if (killed) return;
      reject(new Error(`无法启动 Python 进程: ${err.message}\n请确认 Python 已安装并配置正确（当前路径: ${pythonPath}）`));
    });

    proc.on('close', (code) => {
      if (killed) return;
      clearTimeout(timer);

      if (code !== 0) {
        // Provide actionable error messages based on stderr content
        let errorHint = '';
        if (stderr) {
          if (stderr.includes('ModuleNotFoundError') || stderr.includes('ImportError')) {
            const match = stderr.match(/ModuleNotFoundError: No module named '(\w+)'/);
            const pkg = match ? match[1] : '';
            errorHint = `\n提示: 缺少 Python 包"${pkg || '某依赖'}"，请运行: pip install -r requirements.txt`;
          } else if (stderr.includes('FileNotFoundError')) {
            errorHint = '\n提示: 请检查 --data 参数指定的数据文件或目录是否存在';
          } else if (stderr.includes('PermissionError')) {
            errorHint = '\n提示: 文件权限不足，请检查数据文件访问权限';
          }
        }
        console.error(`${colors.critical}[Python 错误]${colors.reset}`);
        if (stderr) {
          // Show last 10 lines of stderr for context
          const stderrLines = stderr.trim().split('\n').slice(-10);
          for (const line of stderrLines) {
            console.error(`${colors.dim}${line}${colors.reset}`);
          }
        }
        reject(new Error(`Python 进程异常退出（退出码: ${code}）${errorHint}`));
      } else {
        resolve(stdout);
      }
    });
  });
}

async function main() {
  const program = new Command();

  program
    .name('spc-sentry')
    .description('卫健委上报指标 SPC 异常检测 CLI')
    .version('1.0.0')
    .option('-d, --data <path>', '数据文件或目录路径', '')
    .option('-c, --config <path>', '配置文件路径 (JSON/YAML)', '')
    .option('-o, --output <path>', '输出文件路径', '')
    .option(
      '-f, --format <type>',
      '输出格式: json | html | cli',
      'cli'
    )
    .option(
      '--python-path <path>',
      'Python 解释器路径',
      'python'
    )
    .option(
      '--no-color',
      '禁用彩色输出'
    )
    .option(
      '-v, --verbose',
      '详细输出（显示所有告警）',
      false
    )
    .option(
      '--timeout <seconds>',
      '分析超时时间（秒）',
      '60'
    );

  program.parse();

  const opts = program.opts();

  // Check Python installation
  if (!checkPythonInstalled()) {
    console.error(`${colors.critical}错误: 未检测到 Python。请确保已安装 Python 3.8+ 并将其加入 PATH。${colors.reset}`);
    process.exit(1);
  }

  // Check Python packages
  if (!checkPythonPackages(opts.pythonPath)) {
    process.exit(1);
  }

  // Build Python arguments
  const pyArgs: string[] = [];

  if (opts.data) {
    pyArgs.push('--data', opts.data);
  }

  if (opts.config) {
    pyArgs.push('--config', opts.config);
  }

  // HTML format requires --output file path; JSON/CLI write to stdout
  if (opts.format === 'html' && opts.output) {
    pyArgs.push('--output', opts.output);
  }

  pyArgs.push('--format', opts.format === 'html' ? 'html' : opts.format === 'json' ? 'json' : 'cli');

  if (opts.format === 'cli') {
    pyArgs.push('--mode', opts.verbose ? 'detailed' : 'concise');
  }

  const timeoutMs = parseInt(opts.timeout, 10) * 1000;

  try {
    const output = await runPythonAnalysis(pyArgs, opts.pythonPath, timeoutMs);

    if (opts.format === 'json') {
      // Validate JSON before output
      try {
        JSON.parse(output);
        if (opts.output) {
          // Write to output file
          fs.writeFileSync(opts.output, output, 'utf-8');
          console.log(`${colors.dim}JSON 报告已写入: ${opts.output}${colors.reset}`);
        } else {
          console.log(output);
        }
      } catch {
        console.error(`${colors.critical}错误: Python 输出不是合法的 JSON${colors.reset}`);
        console.error(`${colors.dim}${output.substring(0, 500)}${colors.reset}`);
        process.exit(1);
      }
    } else if (opts.format === 'cli') {
      // Parse JSON from Python and format as CLI output
      try {
        const result: SPCResult = JSON.parse(output);
        if (!opts.color) {
          // Strip ANSI codes if --no-color
          process.stdout.write(output.replace(/\x1b\[[0-9;]*m/g, ''));
        } else {
          formatCliOutput(result, opts.verbose);
        }
      } catch (e) {
        // If parsing fails, just output as-is
        console.log(output);
      }
    } else if (opts.format === 'html') {
      if (opts.output) {
        console.log(`${colors.dim}HTML 报告已生成: ${opts.output}${colors.reset}`);
        openInBrowser(opts.output);
      } else {
        console.log(`${colors.dim}HTML 报告已输出到 stdout${colors.reset}`);
        console.log(output);
      }
    }
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    console.error(`${colors.critical}分析失败: ${message}${colors.reset}`);
    process.exit(1);
  }
}

main().catch((err) => {
  console.error(`${colors.critical}未捕获的错误: ${err}${colors.reset}`);
  process.exit(1);
});
