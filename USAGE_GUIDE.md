# 使用指南

## 环境要求

- Python 3.8+
- 依赖：`pip install requests`

## 配置

### 1. API Key 配置

```bash
cp config.example.json config.json
```

编辑 `config.json`：

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `api.api_key` | DeepSeek API Key（**必填**） | `""` |
| `api.api_base` | API 地址（可切换其他服务商） | `https://api.deepseek.com/v1/chat/completions` |
| `api.model` | AI 模型名 | `deepseek-chat` |
| `api.temperature` | AI 输出温度 (0-1) | `0.3` |
| `api.enable_internet_search` | 允许 AI 联网搜索 | `true` |
| `monitor.fetch_timeout` | 数据获取超时（秒） | `5` |
| `monitor.value_tolerance` | 条件比较容差 | `0.001` |
| `monitor.default_interval` | 默认监控间隔（秒） | `1` |

### 2. 切换其他 AI 服务商

```json
{
  "api": {
    "api_base": "https://api.siliconflow.cn/v1/chat/completions",
    "model": "deepseek-ai/DeepSeek-V3",
    "api_key": "sk-xxx"
  }
}
```

## 运行

```bash
cd 股票监控提醒与分析系统
python3 stock_monitor.py
```

## GUI 使用说明

### 主界面

| 区域 | 说明 |
|------|------|
| 股票列表 | 显示监控的股票代码、名称、实时数据、监控条件 |
| 操作按钮 | 添加/编辑/删除股票、添加/编辑/删除条件 |
| 右下功能 | AI分析、导入/导出配置、设置、刷新 |
| 底部状态栏 | 当前时间、监控股票数、监控间隔 |

### 添加股票

1. 点击「添加股票」按钮
2. 输入股票代码（如 `518880`、`600519`）
3. 可选输入股票名称
4. 点击确定 — 股票会出现在列表中并自动开始监控

### 设置监控条件

1. 选中一只股票
2. 点击「添加条件」
3. 选择监控指标（最新价/涨幅/成交量 等）
4. 选择运算符（> / >= / < / <= / == / !=）
5. 输入阈值
6. 可选备注说明
7. 点击确定

### AI 深度分析

1. 选中一只股票
2. 点击「AI分析」
3. 等待约 30-60 秒（API 调用 + 联网搜索）
4. 分析结果以美观中文格式弹出

### 管理股票

| 操作 | 说明 |
|------|------|
| 删除股票 | 选中后点击「删除股票」 |
| 添加条件 | 选中后点击「添加条件」 |
| 编辑条件 | 双击条件行 或 选中后点击「编辑条件」 |
| 删除条件 | 选中条件后点击「删除条件」 |
| 导入配置 | 从 JSON 文件批量导入股票列表 |
| 导出配置 | 批量导出当前所有监控配置到 JSON |
| 清空监控 | 删除所有股票和配置 |
| 刷新数据 | 立即刷新所有股票实时数据 |

## 输出文件

| 文件 | 说明 |
|------|------|
| `monitor_config/{code}.json` | 每个股票的监控配置（条件列表） |
| `strategy/{code}.json` | 价格条件触发时生成的策略文件 |
| `monitor_settings.json` | 监控间隔设置 |
| `monitor_log.txt` | 运行日志（条件触发记录） |

## 常见问题

**Q: 股票不显示实时数据？**
A: 国内网络才能访问腾讯/新浪财经 API。海外 VPS 可能无法获取数据。

**Q: AI 分析失败？**
A: 检查 `config.json` 中的 `api_key` 是否正确。DeepSeek API 需要注册获取。

**Q: 条件触发没有弹窗？**
A: macOS 上 tkinter 的右下角弹窗可能被系统拦截。检查 `monitor_log.txt` 确认是否触发。

**Q: 如何批量添加很多股票？**
A: 使用「导入配置」功能，准备 JSON 文件格式如下：
```json
[
  {"stock_code": "518880", "stock_name": "黄金ETF", "conditions": [...]},
  {"stock_code": "600519", "stock_name": "贵州茅台", "conditions": [...]}
]
```
