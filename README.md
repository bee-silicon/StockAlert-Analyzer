# 股票监控提醒与分析系统

多指标实时监控 A 股/ETF，支持 19 种监控指标，条件触发时弹窗提醒、生成策略文件，内置 AI 深度分析。

## 系统流程

```
config.json 加载（API Key / 监控参数）
    ↓
添加股票 → 设置监控条件（价格/涨幅/成交量等）
    ↓
MonitorThread 后台轮询（1-60秒间隔）
    ↓
腾讯→新浪→东方财富 多数据源自动切换
    ↓
条件触发 → 右下角弹窗 + 日志 + 策略文件
    ↓
选中股票 → AI 深度分析（DeepSeek）
        ↓
        基本面 / 技术面 / 短线 / 波段 / 长线 / 超长线 / 长期持有
```

## 功能特性

### 📊 19 种监控指标

| 指标 | 字段 | 方向支持 |
|------|------|----------|
| 最新价 `元` | price | 任意 |
| 涨幅 `%` | up_percent | 仅上涨 |
| 跌幅 `%` | down_percent | 仅下跌 |
| 成交量 `手` | volume | 任意 |
| 成交额 `元→万/亿` | amount | 任意 |
| 换手率 `%` | turnover | 任意 |
| 市盈率 PE | pe | 任意 |
| 市净率 PB | pb | 任意 |
| 总市值 `亿` | market_cap | 任意 |
| 流通市值 `亿` | float_market_cap | 任意 |
| 量比 | volume_ratio | 任意 |
| 委比 `%` | entrust_ratio | 任意 |
| 内盘 `手` | inside | 任意 |
| 外盘 `手` | outside | 任意 |
| 振幅 `%` | amplitude | 任意 |
| 最高价 `元` | high | 任意 |
| 最低价 `元` | low | 任意 |
| 今开 `元` | open | 任意 |
| 昨收 `元` | prev_close | 任意 |

### 🔔 实时监控

- 多数据源自动轮询：腾讯财经 → 新浪财经 → 东方财富
- 每个股票可设多个条件，各条件独立启停
- 条件触发时右下角弹出通知 + 写入日志
- 价格条件触发时自动在 `strategy/` 生成/更新策略文件
- 条件恢复后自动重置，可重复触发

### 🤖 AI 深度分析

选中股票点击「AI分析」，调用 DeepSeek API 进行全维度分析：

| 维度 | 包含内容 |
|------|----------|
| 基本面 | 财务健康、盈利能力、股东减持、业绩表现、盈亏、市值、行业趋势/排名/龙头 |
| 技术面 | 趋势判断、支撑压力位、股价历史位置、均线信号、各周期位置 |
| 短线 (1-3月) | 买入区间、目标价、止损价、行业增长率预测 |
| 波段 (1-6月) | 同上 |
| 长线 (1-3年) | 同上 |
| 超长线 (3-5年) | 同上 |
| 长期持有 (5-10年) | 同上 |
| 风险因素 | 列出主要风险 |
| 综合评级 | 强烈买入/买入/持有/卖出/强烈卖出 |

### 🖥️ GUI 界面

- 深色主题，红涨绿跌
- 成交额自动换算：万/亿
- 添加/编辑/删除股票及监控条件
- 批量导入/导出监控配置（JSON）
- 底部状态栏：时间、监控股票数、间隔
- AI 分析结果以美观中文格式展示

## 项目结构

```
├── stock_monitor.py          # 主程序
├── config.json               # 配置文件（含 API Key，已 .gitignore）
├── config.example.json       # 配置模板
├── README.md                 # 本文件
├── USAGE_GUIDE.md            # 使用指南
├── CHANGELOG.md              # 更新日志
├── LICENSE                   # MIT License
├── requirements.txt          # 依赖清单
├── monitor_config/           # 监控配置（自动生成）
├── strategy/                 # 策略文件（自动生成）
└── monitor_log.txt           # 运行日志（自动生成）
```

## 快速开始

```bash
# 1. 安装依赖
pip install requests

# 2. 复制配置模板
cp config.example.json config.json

# 3. 编辑 config.json，填入 DeepSeek API Key
#    "api_key": "sk-your-real-key"

# 4. 启动
python3 stock_monitor.py
```

## 依赖

```
requests
```

Python 标准库（tkinter/json/threading 等）无需额外安装。

## 许可证

MIT License

## 免责声明

本系统仅供学习和研究使用，不构成任何投资建议。AI 分析可能不准确，请结合个人判断。股市有风险，投资需谨慎。
