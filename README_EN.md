# regulatory-metric-spc-sentry

Regulatory Metric Anomaly Detection System — Uses EWMA control charts to establish historical baselines for sensitive metrics reported by hospitals to the National Health Commission, detecting "statistically anomalous but textually normal" manipulation patterns, outputting CLI alerts and a Web dashboard.

## Project Background

Hospitals are required to periodically report multiple sensitive metrics to the National Health Commission (e.g., cesarean section rate, antibiotic use intensity, healthcare-associated infection rate, average length of stay, etc.). Traditional threshold alerts (e.g., "alert when exceeding 50%") cannot detect subtle manipulation behaviors such as "slow gradual drift" or "statistically anomalous but textually normal." This project uses **EWMA control charts** to establish metric historical baselines and automatically detect drifts.

## Core Features

- **SPC Engine**: EWMA control charts + historical baseline calculation + alerting rules (Western Electric rules)
- **Multi-source data adapters**: CSV, Excel, multi-sheet batch import
- **Multiple output formats**: CLI color output, JSON structured reports, HTML control charts, Web dashboard
- **Python data adapter layer + TypeScript/Node.js CLI + Web visualization**

## Technical Architecture

```
Python data adapter layer + SPC/EWMA engine + alerting rules engine
TypeScript/Node.js CLI + Web visualization dashboard
```

## Installation

### Requirements

- **Python >= 3.8**
- **Node.js >= 16** (for TypeScript CLI and Web services)

### Python Dependencies

```bash
pip install -r requirements.txt
```

### Node.js Dependencies

```bash
npm install
```

## Data Format

### CSV Files

Columns: `metric_name`, `date`, `value`

| metric_name | date | value |
|-------------|------|-------|
| Cesarean Rate | 2024-01 | 42.5 |
| Antibiotic Use Intensity | 2024-01 | 35.2 |

### Excel Files

Supports multiple sheets with configurable field mapping (date_col, value_col, metric_col).

## Usage

### Python CLI

```bash
# JSON report
python -m src.python.main --data data/samples/ --format json --output report.json

# HTML control chart
python -m src.python.main --data data/samples/ --format html --output report.html

# CLI color output
python -m src.python.main --data data/samples/ --format cli

# Custom parameters
python -m src.python.main --data data/samples/ --lambda 0.3 --k 3 --window 12
```

### TypeScript CLI

**Method 1: Global install and run directly**
```bash
npm install -g .
spc-sentry --data data/samples/ --format cli
```

**Method 2: npx direct run (no install required)**
```bash
npx regulatory-metric-spc-sentry --data data/samples/ --format json --output result.json
```

**Method 3: Local ts-node run**
```bash
npx ts-node src/ts/cli/index.ts --data data/samples/ --format json --output result.json
```

### Web Dashboard

```bash
npm start
# Visit http://localhost:3000
```

## SPC Parameter Description

- **λ (lambda)**: EWMA decay factor, default 0.3; smaller values are more sensitive to historical data
- **k**: Control limit coefficient, default 3 (approximately 99.7% confidence interval)
- **window**: Sliding window size, default uses all historical data

## YAML Configuration File

Supports configuring SPC parameters, alerting rules, special events, and metric aliases via YAML files, instead of command-line arguments.

### Quick Start

```bash
# Copy example configuration
cp config.example.yaml config.yaml

# Edit config.yaml to customize configuration

# Run using config file
python -m src.python.main --data data/samples/ --config config.yaml --format cli
```

### Configuration Options

| Config Item | Description | Default |
|------------|-------------|---------|
| `lambda_` | EWMA decay factor | 0.3 |
| `k` | Control limit multiplier | 3.0 |
| `window_size` | Baseline sliding window, 0 means all | 0 |
| `ddof` | Standard deviation degrees of freedom | 1 |

### Alert Rules Configuration (rules)

| Config Item | Description | Default |
|------------|-------------|---------|
| `point_outside_enabled` | Enable single point outside rule | true |
| `run_enabled` | Enable consecutive same-side rule | true |
| `run_n` | Trigger after N consecutive same-side points | 8 |
| `trend_enabled` | Enable monotonic trend rule | true |
| `trend_n` | Trigger after N consecutive trend points | 6 |
| `double_trend_enabled` | Enable double trend rule | true |
| `double_trend_n` | Trigger when 2N points fall on same side | 4 |
| `critical_std_multiplier` | CRITICAL threshold (standard deviation multiplier) | 2.0 |

### Special Events Configuration (special_events)

During special events (e.g., epidemics, policy changes, inspection visits, etc.), control limits can be temporarily relaxed:

```yaml
special_events:
  - name: "Lockdown Period"
    start_date: "2022-06-01"
    end_date: "2022-08-31"
    relaxation_factor: 1.5
```

### Metric Aliases Configuration (metric_aliases)

When metric names in the data file do not match standard names, use alias mapping:

```yaml
metric_aliases:
  "C-section": "Cesarean Rate"
  "DDD": "Antibiotic Use Intensity"
```

### Notification Configuration (notifications) (Optional Feature)

Supports email and DingTalk group robot notification channels. Automatically pushes notifications when CRITICAL level alerts are detected:

```yaml
notifications:
  # Email notification
  email:
    enabled: false  # Set to true to enable
    dry_run: true   # Test mode, does not actually send
    min_severity: "CRITICAL"  # Minimum trigger level
    smtp_host: "smtp.gmail.com"
    smtp_port: 465
    username: "your_email@gmail.com"
    password: "your_app_password"  # Gmail requires App Password
    from_addr: "your_email@gmail.com"
    to_addrs:
      - "recipient@example.com"
    use_ssl: true

  # DingTalk notification
  dingtalk:
    enabled: false  # Set to true to enable
    dry_run: true   # Test mode, does not actually send
    min_severity: "CRITICAL"
    webhook_url: "https://oapi.dingtalk.com/robot/send?access_token=YOUR_TOKEN"
    secret: ""  # Security mode signature key (optional)
    at_mobiles: []  # @everyone mobile number list (optional)
```

> **Tip**: For first-time use, it is recommended to set `dry_run: true` first, observe console output to confirm the configuration is correct, then change to `false`.

## Project Structure

```
regulatory-metric-spc-sentry/
├── src/
│   ├── python/          # Python data adapter layer + SPC engine
│   │   ├── adapters/    # CSV/Excel loaders
│   │   ├── spc/         # Baseline/EWMA/Control limits/Alert rules
│   │   ├── reporting/   # JSON/HTML/CLI report generators
│   │   └── notifiers/   # Email/DingTalk notifiers (optional)
│   └── ts/              # TypeScript CLI + Web
│       ├── cli/         # CLI entry point
│       └── server/      # Express Web service
├── data/
│   └── samples/         # Sample data
├── templates/           # HTML templates
├── tests/               # Test files
├── config.example.yaml   # Configuration file example
└── README.md
```

## License

MIT

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
