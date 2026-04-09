# regulatory-metric-spc-sentry

上报指标统计异常检测系统 — 用 EWMA 控制图建立医院上报卫健委敏感指标的历史基线，检测「统计异常但文本正常」的操控模式，输出 CLI 告警和 Web 仪表盘。

## 项目背景

医院需定期向卫健委上报多项敏感指标（剖宫产率、抗菌药物使用强度、院感发生率、平均住院日等）。传统的阈值告警（如「超过 50% 就报警」）无法检测「缓慢逐渐偏离」「统计异常但文本正常」的微妙操控行为。本项目用 **EWMA 控制图** 建立指标历史基线，自动发现漂移。

## 核心功能

- **SPC 引擎**：EWMA 控制图 + 历史基线计算 + 告警规则（Western Electric 规则）
- **多数据源适配**：CSV、Excel、多 Sheet 批量导入
- **多输出形态**：CLI 彩色输出、JSON 结构化报告、HTML 控制图、Web 仪表盘
- **Python 数据适配层 + TypeScript/Node.js CLI + Web 可视化**

## 技术架构

```
Python 数据适配层 + SPC/EWMA 引擎 + 告警规则引擎
TypeScript/Node.js CLI + Web 可视化看板
```

## 安装

### 环境要求

- **Python >= 3.8**
- **Node.js >= 16**（用于 TypeScript CLI 和 Web 服务）

### Python 依赖

```bash
pip install -r requirements.txt
```

### Node.js 依赖

```bash
npm install
```

## 数据格式

### CSV 文件

列：`metric_name`, `date`, `value`

| metric_name | date | value |
|-------------|------|-------|
| 剖宫产率 | 2024-01 | 42.5 |
| 抗菌药物使用强度 | 2024-01 | 35.2 |

### Excel 文件

支持多 Sheet，字段可配置映射（date_col, value_col, metric_col）。

## 使用方法

### Python CLI

```bash
# JSON 报告
python -m src.python.main --data data/samples/ --format json --output report.json

# HTML 控制图
python -m src.python.main --data data/samples/ --format html --output report.html

# CLI 彩色输出
python -m src.python.main --data data/samples/ --format cli

# 自定义参数
python -m src.python.main --data data/samples/ --lambda 0.3 --k 3 --window 12
```

### TypeScript CLI

**方式一：全局安装后直接运行**
```bash
npm install -g .
spc-sentry --data data/samples/ --format cli
```

**方式二：npx 直接运行（无需安装）**
```bash
npx regulatory-metric-spc-sentry --data data/samples/ --format json --output result.json
```

**方式三：本地 ts-node 运行**
```bash
npx ts-node src/ts/cli/index.ts --data data/samples/ --format json --output result.json
```

### Web 仪表盘

```bash
npm start
# 访问 http://localhost:3000
```

## SPC 参数说明

- **λ (lambda)**：EWMA 衰减因子，默认 0.3，越小对历史数据越敏感
- **k**：控制限系数，默认 3（约 99.7% 置信区间）
- **window**：滑动窗口大小，默认使用全部历史数据

## YAML 配置文件

支持通过 YAML 文件配置 SPC 参数、告警规则、特殊事件和指标别名，替代命令行参数。

### 快速开始

```bash
# 复制示例配置
cp config.example.yaml config.yaml

# 编辑 config.yaml 自定义配置

# 使用配置文件运行
python -m src.python.main --data data/samples/ --config config.yaml --format cli
```

### 配置项说明

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `lambda_` | EWMA 衰减因子 | 0.3 |
| `k` | 控制限倍数 | 3.0 |
| `window_size` | 基线滑动窗口，0 表示全部 | 0 |
| `ddof` | 标准差自由度 | 1 |

### 告警规则配置（rules）

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `point_outside_enabled` | 启用单点超出规则 | true |
| `run_enabled` | 启用连续同侧规则 | true |
| `run_n` | 连续 N 点同侧触发 | 8 |
| `trend_enabled` | 启用单调趋势规则 | true |
| `trend_n` | 连续 N 点趋势触发 | 6 |
| `double_trend_enabled` | 启用双趋势规则 | true |
| `double_trend_n` | 2N 点落在同侧触发 | 4 |
| `critical_std_multiplier` | CRITICAL 阈值（标准差倍数） | 2.0 |

### 特殊事件配置（special_events）

在特殊事件期间（如疫情、政策调整、评审检查等），临时放宽控制限：

```yaml
special_events:
  - name: "疫情封控"
    start_date: "2022-06-01"
    end_date: "2022-08-31"
    放宽倍数: 1.5
```

### 指标别名配置（metric_aliases）

当数据文件中的指标名称与标准名称不一致时，使用别名映射：

```yaml
metric_aliases:
  "剖宫产": "剖宫产率"
  "DDD": "抗菌药物使用强度"
```

### 告警通知配置（notifications）（可选功能）

支持邮件和钉钉群机器人两种通知渠道。当检测到 CRITICAL 级别告警时自动推送通知：

```yaml
notifications:
  # 邮件通知
  email:
    enabled: false  # 设为 true 启用
    dry_run: true   # 测试模式，不实际发送
    min_severity: "CRITICAL"  # 最低触发等级
    smtp_host: "smtp.gmail.com"
    smtp_port: 465
    username: "your_email@gmail.com"
    password: "your_app_password"  # Gmail 需要 App Password
    from_addr: "your_email@gmail.com"
    to_addrs:
      - "recipient@example.com"
    use_ssl: true

  # 钉钉通知
  dingtalk:
    enabled: false  # 设为 true 启用
    dry_run: true   # 测试模式，不实际发送
    min_severity: "CRITICAL"
    webhook_url: "https://oapi.dingtalk.com/robot/send?access_token=YOUR_TOKEN"
    secret: ""  # 安全模式签名密钥（可选）
    at_mobiles: []  # @所有人手机号列表（可选）
```

> **提示**：首次使用建议先设置 `dry_run: true`，观察控制台输出确认配置正确后再改为 `false`。

## 项目结构

```
regulatory-metric-spc-sentry/
├── src/
│   ├── python/          # Python 数据适配层 + SPC 引擎
│   │   ├── adapters/    # CSV/Excel 加载器
│   │   ├── spc/         # 基线/EWMA/控制限/告警规则
│   │   ├── reporting/   # JSON/HTML/CLI 报告生成器
│   │   └── notifiers/   # 邮件/钉钉通知器（可选）
│   └── ts/              # TypeScript CLI + Web
│       ├── cli/         # CLI 入口
│       └── server/      # Express Web 服务
├── data/
│   └── samples/         # 示例数据
├── templates/           # HTML 模板
├── tests/               # 测试文件
├── config.example.yaml   # 配置文件示例
└── README.md
```

## License

MIT

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
