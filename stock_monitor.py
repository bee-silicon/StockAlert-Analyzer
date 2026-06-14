#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通用股票监控系统
================
多指标实时监控 A 股/ETF，支持价格、涨幅、跌幅、成交量等 19 种监控指标，
条件触发时右下角弹窗提醒、生成策略文件，内置 AI 深度分析功能。

功能：
- 19 种监控指标：最新价、涨幅、跌幅、成交量、成交额、换手率、PE/PB、
  总市值、流通市值、量比、委比、内盘、外盘、振幅、最高/最低价、今开、昨收
- 每个股票可设置多个监控条件，条件触发时弹窗并打印日志
- 价格条件触发时自动在 strategy/ 文件夹生成/更新策略文件
- 监控间隔可调（1-60 秒），批量导入/导出配置
- 多数据源自动轮询：腾讯财经 → 新浪财经 → 东方财富
- AI 深度分析：选中股票调用 DeepSeek API 全维度分析
  （基本面/技术面/短线/波段/长线/超长线/长期持有）
- 深色主题，红涨绿跌，成交额自动换算（万/亿）
- 底部状态栏显示时间、监控股票数、间隔

配置：
    config.json — API Key、API 地址、模型等配置

用法：
    python3 stock_monitor.py
    # 首次使用请：cp config.example.json config.json
    # 然后在 config.json 中填入你的 DeepSeek API Key
"""

import os
import json
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
import urllib.request
import ssl
import subprocess
import requests

# ==================== 配置文件加载 ====================
CONFIG_FILE = "config.json"

def load_config() -> dict:
    """从 config.json 加载配置"""
    default = {
        "api": {
            "api_key": "",
            "api_base": "https://api.deepseek.com/v1/chat/completions",
            "model": "deepseek-chat",
            "temperature": 0.3,
            "enable_internet_search": True
        },
        "monitor": {
            "fetch_timeout": 5,
            "value_tolerance": 0.001,
            "default_interval": 1
        }
    }
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                user = json.load(f)
            def deep_merge(base, override):
                for k, v in override.items():
                    if k in base and isinstance(base[k], dict) and isinstance(v, dict):
                        deep_merge(base[k], v)
                    else:
                        base[k] = v
            deep_merge(default, user)
        except Exception as e:
            print(f"[警告] 加载 {CONFIG_FILE} 失败: {e}，使用默认配置")
    return default

_CONFIG = load_config()

DEEPSEEK_API_KEY = _CONFIG["api"]["api_key"]
AI_API_BASE = _CONFIG["api"]["api_base"]
AI_MODEL = _CONFIG["api"]["model"]
AI_TEMPERATURE = _CONFIG["api"]["temperature"]
AI_ENABLE_SEARCH = _CONFIG["api"]["enable_internet_search"]

FETCH_TIMEOUT = _CONFIG["monitor"]["fetch_timeout"]
VALUE_TOLERANCE = _CONFIG["monitor"]["value_tolerance"]
DEFAULT_INTERVAL = _CONFIG["monitor"]["default_interval"]

# ==================== 目录配置 ====================
MONITOR_DIR = "monitor_config"
SETTINGS_FILE = "monitor_settings.json"
STRATEGY_DIR = "strategy"
LOG_FILE = "monitor_log.txt"

# 颜色定义
BG_COLOR = "#1E1E1E"
FG_COLOR = "#FFFFFF"
ENTRY_BG = "#333333"
BTN_BG = "#3C3C3C"
BTN_ACTIVE = "#4A4A4A"
HIGHLIGHT = "#2D5A8A"
UP_COLOR = "#FF3333"
DOWN_COLOR = "#33CC33"
FLAT_COLOR = "#FFFFFF"
TREE_BG = "#252525"
TREE_FG = "#CCCCCC"
HEADING_BG = "#333333"
HEADING_FG = "#FFFFFF"

FONT = ('微软雅黑', 10)
FONT_BOLD = ('微软雅黑', 10, 'bold')
FONT_SMALL = ('微软雅黑', 9)

# ==================== 预定义监控指标 ====================
MONITOR_FIELDS = [
    {"name": "最新价", "field": "price", "unit": "元", "precision": 2},
    {"name": "涨幅", "field": "up_percent", "unit": "%", "precision": 2, "real_field": "change_percent", "direction": "up"},
    {"name": "跌幅", "field": "down_percent", "unit": "%", "precision": 2, "real_field": "change_percent", "direction": "down"},
    {"name": "成交量", "field": "volume", "unit": "手", "precision": 0},
    {"name": "成交额", "field": "amount", "unit": "元", "precision": 2, "format_func": "format_amount"},
    {"name": "换手率", "field": "turnover", "unit": "%", "precision": 2},
    {"name": "市盈率(PE)", "field": "pe", "unit": "", "precision": 2},
    {"name": "市净率(PB)", "field": "pb", "unit": "", "precision": 2},
    {"name": "总市值", "field": "market_cap", "unit": "亿", "precision": 2},
    {"name": "流通市值", "field": "float_market_cap", "unit": "亿", "precision": 2},
    {"name": "量比", "field": "volume_ratio", "unit": "", "precision": 2},
    {"name": "委比", "field": "entrust_ratio", "unit": "%", "precision": 2},
    {"name": "内盘", "field": "inside", "unit": "手", "precision": 0},
    {"name": "外盘", "field": "outside", "unit": "手", "precision": 0},
    {"name": "振幅", "field": "amplitude", "unit": "%", "precision": 2},
    {"name": "最高价", "field": "high", "unit": "元", "precision": 2},
    {"name": "最低价", "field": "low", "unit": "元", "precision": 2},
    {"name": "今开", "field": "open", "unit": "元", "precision": 2},
    {"name": "昨收", "field": "prev_close", "unit": "元", "precision": 2},
]

FIELD_TO_NAME = {item["field"]: item["name"] for item in MONITOR_FIELDS}
FIELD_UNIT = {item["field"]: item["unit"] for item in MONITOR_FIELDS}
FIELD_PRECISION = {item["field"]: item["precision"] for item in MONITOR_FIELDS}
FIELD_FORMAT = {item["field"]: item.get("format_func") for item in MONITOR_FIELDS}
FIELD_REAL = {item["field"]: item.get("real_field", item["field"]) for item in MONITOR_FIELDS}
FIELD_DIRECTION = {item["field"]: item.get("direction") for item in MONITOR_FIELDS if "direction" in item}

OPERATORS = [">", ">=", "<", "<=", "==", "!="]

# 运算符映射（用于显示）
OPERATOR_MAP = {
    '>': '大于',
    '>=': '大于等于',
    '<': '小于',
    '<=': '小于等于',
    '==': '等于',
    '!=': '不等于'
}

# 中文符号映射（用于策略文件）
CHINESE_OP_MAP = {
    '>=': '≥',
    '<=': '≤',
    '>': '>',
    '<': '<',
    '==': '=',
    '!=': '≠'
}

# ==================== 数据获取函数（按顺序尝试）====================
SESSION = requests.Session()
SESSION.trust_env = False
SESSION.proxies = {'http': None, 'https': None}

def fetch_from_tencent_stock(market, code):
    """腾讯财经数据源（返回完整字典，成交额单位为万）"""
    prefix = market.lower()
    url = f'http://qt.gtimg.cn/q={prefix}{code}'
    try:
        resp = SESSION.get(url, timeout=FETCH_TIMEOUT)
        resp.encoding = 'gbk'
        data = resp.text
        if data.startswith('v_'):
            parts = data.split('="')[1].split('~')
            if len(parts) > 45:
                price = float(parts[3])
                pre_close = float(parts[4])
                if pre_close != 0:
                    change = price - pre_close
                    change_percent = (change / pre_close) * 100
                    change_percent = round(change_percent, 2)
                    data_dict = {
                        'price': price,
                        'prev_close': pre_close,
                        'open': float(parts[5]) if parts[5] else 0,
                        'high': float(parts[33]) if parts[33] else 0,
                        'low': float(parts[34]) if parts[34] else 0,
                        'volume': float(parts[36]) if len(parts) > 36 else 0,      # 手
                        'amount': float(parts[37]) if len(parts) > 37 else 0,      # 万
                        'turnover': float(parts[38]) if len(parts) > 38 else 0,    # %
                        'pe': float(parts[39]) if len(parts) > 39 else 0,
                        'pb': float(parts[46]) if len(parts) > 46 else 0,
                        'market_cap': float(parts[44]) if len(parts) > 44 else 0,  # 亿
                        'amplitude': float(parts[43]) if len(parts) > 43 else 0,
                        'change_percent': change_percent,
                        'source': '腾讯财经'
                    }
                    return data_dict
    except Exception as e:
        print(f"腾讯财经数据源失败: {e}")
    return None

def fetch_from_sina_stock(market, code):
    """新浪财经数据源（返回完整字典，成交额单位为元）"""
    url = f'http://hq.sinajs.cn/list={market}{code}'
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Referer': 'http://finance.sina.com.cn',
    }
    try:
        resp = SESSION.get(url, headers=headers, timeout=FETCH_TIMEOUT)
        if resp.status_code != 200:
            return None
        resp.encoding = 'gbk'
        data = resp.text.strip()
        if data.startswith('var hq_str'):
            content = data.split('="')[1].rstrip('";')
            parts = content.split(',')
            if len(parts) >= 32:
                price = float(parts[3])
                pre_close = float(parts[2])
                if pre_close != 0:
                    change = price - pre_close
                    change_percent = (change / pre_close) * 100
                    change_percent = round(change_percent, 2)
                    data_dict = {
                        'price': price,
                        'prev_close': pre_close,
                        'open': float(parts[1]) if parts[1] else 0,
                        'high': float(parts[4]) if parts[4] else 0,
                        'low': float(parts[5]) if parts[5] else 0,
                        'volume': float(parts[8]) if len(parts) > 8 else 0,    # 手
                        'amount': float(parts[9]) if len(parts) > 9 else 0,    # 元
                        'change_percent': change_percent,
                        'source': '新浪财经'
                    }
                    return data_dict
    except Exception as e:
        print(f"新浪股票解析错误: {e}")
    return None

def fetch_from_eastmoney_stock(market, code):
    """东方财富数据源（返回完整字典，成交额单位为元）"""
    secid = f"{'1' if code.startswith('6') else '0'}.{code}"
    url = f"https://push2.eastmoney.com/api/qt/stock/get?secid={secid}&fields=f43,f44,f45,f46,f47,f48,f50,f51,f52,f57,f58,f60,f162,f167,f170"
    try:
        resp = SESSION.get(url, timeout=FETCH_TIMEOUT)
        data = resp.json()
        if 'data' in data and data['data']:
            d = data['data']
            # 东方财富字段需要除以100（价格、成交额等字段通常放大100倍）
            price = d.get('f43', 0) / 100
            pre_close = d.get('f60', 0) / 100
            if pre_close != 0:
                change = price - pre_close
                change_percent = (change / pre_close) * 100
                change_percent = round(change_percent, 2)
                data_dict = {
                    'price': price,
                    'prev_close': pre_close,
                    'open': d.get('f46', 0) / 100,
                    'high': d.get('f44', 0) / 100,
                    'low': d.get('f45', 0) / 100,
                    'volume': d.get('f47', 0),               # 手
                    'amount': d.get('f48', 0) / 100,          # 元
                    'turnover': d.get('f168', 0) / 100,       # %
                    'market_cap': d.get('f20', 0) / 10000,    # 亿（假设f20为总市值元）
                    'pe': d.get('f162', 0) / 100,
                    'pb': d.get('f167', 0) / 100,
                    'change_percent': change_percent,
                    'source': '东方财富'
                }
                return data_dict
    except Exception as e:
        print(f"东方财富数据源失败: {e}")
    return None

STOCK_SOURCES = [
    ('腾讯财经', fetch_from_tencent_stock),
    ('新浪财经', fetch_from_sina_stock),
    ('东方财富', fetch_from_eastmoney_stock)
]

def get_stock_realtime(stock_code: str, market: str = None) -> Optional[Dict[str, Any]]:
    """按顺序尝试各个数据源获取股票实时数据，返回完整字典"""
    if not market:
        market = infer_market(stock_code)

    for source_name, source_func in STOCK_SOURCES:
        try:
            data_dict = source_func(market, stock_code)
            if data_dict and data_dict.get('price', 0) > 0:
                print(f"使用 {source_name} 获取 {stock_code} 成功，成交额：{data_dict.get('amount')} 万")
                return data_dict
        except Exception as e:
            print(f"{source_name} 获取 {stock_code} 异常: {e}")
            continue

    print(f"所有数据源获取 {stock_code} 均失败")
    return None

def get_stock_fundamentals(stock_code: str) -> Optional[Dict]:
    """获取股票基本面数据（复用实时数据中的字段）"""
    data = get_stock_realtime(stock_code)
    if data:
        return {
            'price': data.get('price', 0),
            'pe': data.get('pe', 0),
            'pb': data.get('pb', 0),
            'market_cap': data.get('market_cap', 0),
            'turnover': data.get('turnover', 0),
            'high': data.get('high', 0),
            'low': data.get('low', 0),
            'source': data.get('source', '')
        }
    return None

# ==================== 均线获取类（用于AI分析）====================
class StockMA:
    """获取股票均线数据（简化版，仅用于AI分析）"""
    def get_ma(self, stock_code: str) -> Optional[Dict]:
        return None

def get_historical_extremes(stock_code: str) -> Optional[Dict]:
    return None

# ==================== DeepSeek 分析函数 ====================
def analyze_stock_with_deepseek(api_key: str, stock_code: str, stock_name: str, context: str = "") -> dict:
    """调用 DeepSeek API 分析股票"""
    url = AI_API_BASE
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    today = datetime.now().strftime("%Y-%m-%d")
    prompt = f"""请分析股票 {stock_name}（代码：{stock_code}），今天是 {today}。

以下是该股票的当前数据，请结合这些数据进行分析。务必使用截至今日的最新且权威的数据，特别是 2025 年第三季度报告、2025 年年度报告、2026 年已发布的季度报告（如 Q1 或业绩预告）等。如果数据存在延迟，请注明数据的报告期。

{context}

请从以下几个维度进行分析，并严格按照 JSON 格式返回：

1. 基本面分析（财务状况、盈利能力、股东减持情况、业绩表现、盈亏情况、市值、行业趋势、行业排名、行业龙头及前三名）
   请特别说明近几季和近几年的业绩数据（营收、净利润及同比增长率），如有业绩预告也请列出，并包括机构持股比例和股东户数变化等数据。请确保使用最新的报告期（例如 2025 年第三季报、2025 年年报、2026 年季报）。
2. 技术面分析（趋势、支撑压力位、股价所处历史位置、均线突破/跌破信号、金叉/死叉信号）
   请特别说明当前股价相对于各周期（5日/10日/20日/30日/60日/120日/250日/上市以来）的最高最低价所处位置。
3. 短线分析（1-3个月）：给出买入区间、目标价、止损价，并明确说明当前股价是否适合短线买入，并预测该期限内的行业增长率。
4. 波段分析（1-6个月）：给出买入区间、目标价、止损价，并明确说明当前股价是否适合波段买入，并预测该期限内的行业增长率。
5. 长线分析（1-3年）：给出买入区间、目标价、止损价，并明确说明当前股价是否适合长线买入，并预测该期限内的行业增长率。
6. 超长线分析（3-5年）：给出买入区间、目标价、止损价，并明确说明当前股价是否适合超长线买入，并预测该期限内的行业增长率。
7. 长期持有策略（5-10年）：给出买入区间、目标价（可区间）、止损（可放宽或无），并说明是否适合长期持有，并预测该期限内的行业增长率。
8. 风险因素
9. 综合评级（强烈买入/买入/持有/卖出/强烈卖出）

返回格式要求：
{{
    "stock_code": "股票代码",
    "stock_name": "股票名称",
    "analysis_date": "{today}",
    "fundamental_analysis": {{
        "financial_health": "财务健康度评价",
        "profitability": "盈利能力评价",
        "shareholder_reduction": "股东减持情况（如有）",
        "performance": "业绩表现（结合历史数据，请详细列出近几季/年营收、净利润及同比增长率，并注明数据来源和报告期，务必包含 2025 年第三季报、2025 年年报及 2026 年最新数据）",
        "profit_loss": "盈亏情况",
        "market_cap": "市值（亿元）",
        "industry_trend": "行业趋势",
        "industry_ranking": "行业排名描述（例如：第15名左右，行业中上水平）",
        "industry_top": "行业龙头及前三名（例如：龙头：茅台，前三：茅台、五粮液、泸州老窖）",
        "is_leader": "是否龙头（是/否）",
        "score": "评分（1-10）"
    }},
    "technical_analysis": {{
        "trend": "趋势判断（上升/下降/盘整）",
        "support_level": "支撑位",
        "resistance_level": "压力位",
        "price_position": "股价所处历史位置（高位/中位/低位）",
        "ma_signals": "均线信号描述（例如：价格突破5日线，MA5上穿MA10形成金叉等）",
        "position_details": "各周期高低点位置描述（例如：当前股价高于5日低点，低于10日高点等）",
        "score": "评分（1-10）"
    }},
    "short_term": {{
        "buy_range": "买入区间",
        "target_price": "目标价",
        "stop_loss": "止损价",
        "suitability": "是否适合短线买入（是/否）",
        "reason": "判断理由",
        "industry_growth": "行业增长率预测（例如：5%-8%）",
        "score": "评分（1-10）"
    }},
    "swing_term": {{
        "buy_range": "买入区间",
        "target_price": "目标价",
        "stop_loss": "止损价",
        "suitability": "是否适合波段买入（是/否）",
        "reason": "判断理由",
        "industry_growth": "行业增长率预测（例如：8%-12%）",
        "score": "评分（1-10）"
    }},
    "long_term": {{
        "buy_range": "买入区间",
        "target_price": "目标价",
        "stop_loss": "止损价",
        "suitability": "是否适合长线买入（是/否）",
        "reason": "判断理由",
        "industry_growth": "行业增长率预测（例如：12%-15%）",
        "score": "评分（1-10）"
    }},
    "ultra_long_term": {{
        "buy_range": "买入区间",
        "target_price": "目标价",
        "stop_loss": "止损价",
        "suitability": "是否适合超长线买入（是/否）",
        "reason": "判断理由",
        "industry_growth": "行业增长率预测（例如：15%-20%）",
        "score": "评分（1-10）"
    }},
    "very_long_term": {{
        "buy_range": "买入区间",
        "target_price": "目标价（区间）",
        "stop_loss": "止损价（可放宽）",
        "suitability": "是否适合长期持有（是/否）",
        "reason": "判断理由",
        "industry_growth": "行业增长率预测（例如：20%-30%）",
        "score": "评分（1-10）"
    }},
    "risk_factors": [
        "风险1",
        "风险2",
        "风险3"
    ],
    "overall_rating": "综合评级（强烈买入/买入/持有/卖出/强烈卖出）",
    "summary": "详细总结（不限字数）"
}}

请确保返回的是有效的 JSON 格式，不要包含其他文字说明。
"""
    data = {
        "model": AI_MODEL,
        "messages": [
            {"role": "system", "content": "你是一位专业的A股投资专家，擅长基本面和技术面分析。请使用最新的信息和数据，并确保引用权威数据源（如交易所公告、同花顺、东方财富、公司财报、证监会官网、主流财经媒体）。分析应基于事实和数据，保持客观真实，避免主观臆断。如有需要可通过网络搜索获取。请严格按照要求的 JSON 格式返回分析结果。"},
            {"role": "user", "content": prompt}
        ],
        "temperature": AI_TEMPERATURE,
        "response_format": {"type": "json_object"},
        "enable_internet_search": AI_ENABLE_SEARCH
    }
    try:
        response = requests.post(url, headers=headers, json=data, timeout=60, proxies={'http': None, 'https': None})
        response.raise_for_status()
        result = response.json()
        analysis_content = result['choices'][0]['message']['content']
        try:
            json_result = json.loads(analysis_content)
            return {
                "success": True,
                "data": json_result,
                "raw_response": result
            }
        except json.JSONDecodeError:
            return {
                "success": True,
                "data": None,
                "raw_content": analysis_content,
                "raw_response": result,
                "note": "AI 返回的不是标准 JSON 格式"
            }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "error_type": "network_error"
        }

def infer_market(code: str) -> str:
    return 'sh' if code.startswith(('6', '688', '5')) else 'sz'

def format_value(field: str, value: Any) -> str:
    if value is None:
        return "--"
    fmt = FIELD_FORMAT.get(field)
    if fmt == "format_amount":
        return format_amount(value)
    prec = FIELD_PRECISION.get(field, 2)
    if isinstance(value, (int, float)):
        if prec == 0:
            return f"{value:.0f}"
        else:
            return f"{value:.{prec}f}"
    return str(value)

def format_amount(amount: float) -> str:
    """
    格式化成交额：假设输入值为"万"为单位，
    大于等于10000万（即1亿）显示为x.xx亿，
    否则显示为x.xx万。
    """
    if amount is None:
        return "--"
    if amount >= 10000:  # 1亿 = 10000万
        return f"{amount/10000:.2f}亿"
    else:
        return f"{amount:.2f}万"

# ==================== 监控条件类 ====================
class MonitorCondition:
    def __init__(self, field: str, operator: str, value: float, note: str = "", enabled: bool = True):
        self.field = field
        self.operator = operator
        self.value = value
        self.note = note
        self.enabled = enabled
        self.triggered = False

    def check(self, data: Dict[str, Any]) -> bool:
        real_field = FIELD_REAL.get(self.field, self.field)
        if real_field not in data:
            return False
        current = data[real_field]
        if current is None:
            return False

        direction = FIELD_DIRECTION.get(self.field)
        if direction == "up":
            if current <= 0:
                return False
            compare_val = current
            threshold = self.value
        elif direction == "down":
            if current >= 0:
                return False
            compare_val = -current
            threshold = self.value
        else:
            compare_val = current
            threshold = self.value

        if self.operator == '>':
            return compare_val > threshold + VALUE_TOLERANCE
        elif self.operator == '>=':
            return compare_val >= threshold - VALUE_TOLERANCE
        elif self.operator == '<':
            return compare_val < threshold - VALUE_TOLERANCE
        elif self.operator == '<=':
            return compare_val <= threshold + VALUE_TOLERANCE
        elif self.operator == '==':
            return abs(compare_val - threshold) <= VALUE_TOLERANCE
        elif self.operator == '!=':
            return abs(compare_val - threshold) > VALUE_TOLERANCE
        return False

    def to_dict(self):
        return {
            "field": self.field,
            "operator": self.operator,
            "value": self.value,
            "note": self.note,
            "enabled": self.enabled
        }

    @classmethod
    def from_dict(cls, data: dict):
        return cls(
            field=data["field"],
            operator=data["operator"],
            value=data["value"],
            note=data.get("note", ""),
            enabled=data.get("enabled", True)
        )

    def description(self) -> str:
        field_name = FIELD_TO_NAME.get(self.field, self.field)
        unit = FIELD_UNIT.get(self.field, "")
        return f"{field_name} {self.operator} {self.value:.{FIELD_PRECISION.get(self.field,2)}f}{unit}"

# ==================== 股票监控项 ====================
class StockMonitorItem:
    def __init__(self, stock_code: str, stock_name: str = "", market: str = "", conditions: List[MonitorCondition] = None):
        self.stock_code = stock_code
        self.stock_name = stock_name
        self.market = market if market else infer_market(stock_code)
        self.conditions = conditions if conditions is not None else []
        self.last_data: Dict[str, Any] = {}

    def to_dict(self):
        return {
            "stock_code": self.stock_code,
            "stock_name": self.stock_name,
            "market": self.market,
            "conditions": [c.to_dict() for c in self.conditions]
        }

    @classmethod
    def from_dict(cls, data: dict):
        conditions = [MonitorCondition.from_dict(c) for c in data.get("conditions", [])]
        return cls(
            stock_code=data["stock_code"],
            stock_name=data.get("stock_name", ""),
            market=data.get("market", ""),
            conditions=conditions
        )

# ==================== 监控管理器 ====================
class MonitorManager:
    def __init__(self, monitor_dir: str = MONITOR_DIR):
        self.monitor_dir = monitor_dir
        self.items: List[StockMonitorItem] = []
        self.lock = threading.Lock()
        os.makedirs(self.monitor_dir, exist_ok=True)
        self.load()

    def _get_file_path(self, stock_code: str) -> str:
        return os.path.join(self.monitor_dir, f"{stock_code}.json")

    def load(self):
        items = []
        try:
            for filename in os.listdir(self.monitor_dir):
                if not filename.endswith('.json'):
                    continue
                file_path = os.path.join(self.monitor_dir, filename)
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    item = StockMonitorItem.from_dict(data)
                    items.append(item)
                except Exception as e:
                    print(f"加载文件 {filename} 失败: {e}")
            with self.lock:
                self.items = items
        except Exception as e:
            print(f"加载监控目录失败: {e}")
            self.items = []

    def save_item(self, item: StockMonitorItem):
        file_path = self._get_file_path(item.stock_code)
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(item.to_dict(), f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存文件 {file_path} 失败: {e}")

    def delete_item_file(self, stock_code: str):
        file_path = self._get_file_path(stock_code)
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except Exception as e:
            print(f"删除文件 {file_path} 失败: {e}")

    def add_item(self, item: StockMonitorItem):
        with self.lock:
            for existing in self.items:
                if existing.stock_code == item.stock_code:
                    raise ValueError(f"股票 {item.stock_code} 已存在")
            self.items.append(item)
        self.save_item(item)

    def remove_item(self, index: int):
        with self.lock:
            if 0 <= index < len(self.items):
                item = self.items.pop(index)
                self.delete_item_file(item.stock_code)

    def update_item(self, index: int, item: StockMonitorItem):
        with self.lock:
            if 0 <= index < len(self.items):
                old_item = self.items[index]
                if old_item.stock_code != item.stock_code:
                    self.delete_item_file(old_item.stock_code)
                self.items[index] = item
                self.save_item(item)

    def get_items(self) -> List[StockMonitorItem]:
        with self.lock:
            return self.items.copy()

# ==================== 监控线程 ====================
class MonitorThread(threading.Thread):
    def __init__(self, manager: MonitorManager, app):
        super().__init__(daemon=True)
        self.manager = manager
        self.app = app
        self.running = True
        self.interval = 1

    def set_interval(self, seconds: int):
        self.interval = seconds

    def run(self):
        while self.running:
            try:
                items = self.manager.get_items()
                for item in items:
                    data = get_stock_realtime(item.stock_code, item.market)
                    if data is None:
                        continue
                    with self.manager.lock:
                        item.last_data = data
                        for cond in item.conditions:
                            if not cond.enabled:
                                continue
                            if cond.check(data):
                                if not cond.triggered:
                                    self.app.root.after(0, self.app.on_condition_trigger, item, cond)
                                    cond.triggered = True
                            else:
                                cond.triggered = False
                    self.app.root.after(0, self.app.update_display, item)
            except Exception as e:
                print(f"监控线程异常: {e}")
            time.sleep(self.interval)

    def stop(self):
        self.running = False

# ==================== 编辑条件对话框 ====================
class ConditionEditDialog:
    def __init__(self, parent, title, condition=None):
        self.parent = parent
        self.condition = condition
        self.result = None
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(title)
        self.dialog.geometry("450x400")
        self.dialog.configure(bg=BG_COLOR)
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self.create_widgets()
        self.center_dialog()

    def create_widgets(self):
        frame = tk.Frame(self.dialog, bg=BG_COLOR, padx=20, pady=20)
        frame.pack(fill=tk.BOTH, expand=True)

        # 监控指标
        tk.Label(frame, text="监控指标:", bg=BG_COLOR, fg=FG_COLOR, font=FONT).grid(row=0, column=0, sticky=tk.W, pady=10)
        self.field_var = tk.StringVar()
        field_names = [item["name"] for item in MONITOR_FIELDS]
        self.field_combo = ttk.Combobox(frame, textvariable=self.field_var, values=field_names, state='readonly', width=20)
        self.field_combo.grid(row=0, column=1, pady=10, padx=5, sticky=tk.W)
        self.field_combo.bind('<<ComboboxSelected>>', self.on_field_selected)

        # 运算符
        tk.Label(frame, text="运算符:", bg=BG_COLOR, fg=FG_COLOR, font=FONT).grid(row=1, column=0, sticky=tk.W, pady=10)
        self.operator_var = tk.StringVar()
        self.operator_combo = ttk.Combobox(frame, textvariable=self.operator_var, values=OPERATORS, state='readonly', width=8)
        self.operator_combo.grid(row=1, column=1, pady=10, padx=5, sticky=tk.W)

        # 阈值
        tk.Label(frame, text="阈值:", bg=BG_COLOR, fg=FG_COLOR, font=FONT).grid(row=2, column=0, sticky=tk.W, pady=10)
        self.value_entry = tk.Entry(frame, bg=ENTRY_BG, fg=FG_COLOR, insertbackground=FG_COLOR, font=FONT)
        self.value_entry.grid(row=2, column=1, pady=10, padx=5, sticky=tk.W)
        self.unit_label = tk.Label(frame, text="", bg=BG_COLOR, fg=FG_COLOR, font=FONT)
        self.unit_label.grid(row=2, column=2, padx=5)

        # 提示标签
        self.hint_label = tk.Label(frame, text="", bg=BG_COLOR, fg='#FFA500', font=FONT_SMALL, wraplength=300)
        self.hint_label.grid(row=3, column=0, columnspan=3, pady=10, sticky=tk.W)

        # 备注
        tk.Label(frame, text="备注:", bg=BG_COLOR, fg=FG_COLOR, font=FONT).grid(row=4, column=0, sticky=tk.W, pady=10)
        self.note_entry = tk.Entry(frame, bg=ENTRY_BG, fg=FG_COLOR, insertbackground=FG_COLOR, font=FONT, width=25)
        self.note_entry.grid(row=4, column=1, columnspan=2, pady=10, padx=5, sticky=tk.W)

        # 启用状态
        self.enabled_var = tk.BooleanVar(value=True)
        tk.Checkbutton(frame, text="启用此条件", variable=self.enabled_var,
                       bg=BG_COLOR, fg=FG_COLOR, selectcolor=BG_COLOR, font=FONT).grid(row=5, column=0, columnspan=3, sticky=tk.W, pady=10)

        # 填充现有数据
        if self.condition:
            for item in MONITOR_FIELDS:
                if item["field"] == self.condition.field:
                    self.field_var.set(item["name"])
                    break
            self.operator_var.set(self.condition.operator)
            self.value_entry.insert(0, str(self.condition.value))
            self.note_entry.insert(0, self.condition.note)
            self.enabled_var.set(self.condition.enabled)
            self.on_field_selected()

        # 按钮区域
        btn_frame = tk.Frame(frame, bg=BG_COLOR)
        btn_frame.grid(row=6, column=0, columnspan=3, pady=20)

        tk.Button(btn_frame, text="确定", command=self.ok, bg=BTN_BG, fg=FG_COLOR,
                  activebackground=BTN_ACTIVE, relief=tk.FLAT, font=FONT, width=10).pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="取消", command=self.cancel, bg=BTN_BG, fg=FG_COLOR,
                  activebackground=BTN_ACTIVE, relief=tk.FLAT, font=FONT, width=10).pack(side=tk.LEFT, padx=10)

    def on_field_selected(self, event=None):
        field_name = self.field_var.get()
        for item in MONITOR_FIELDS:
            if item["name"] == field_name:
                self.unit_label.config(text=item["unit"])
                direction = item.get("direction")
                if direction == "up":
                    self.hint_label.config(text="涨幅阈值应为正数，例如5表示涨5%")
                    if not self.operator_var.get():
                        self.operator_var.set(">=")
                elif direction == "down":
                    self.hint_label.config(text="跌幅阈值应为正数，例如3表示跌3%")
                    if not self.operator_var.get():
                        self.operator_var.set("<=")
                else:
                    self.hint_label.config(text="")
                break

    def center_dialog(self):
        self.dialog.update_idletasks()
        width = self.dialog.winfo_width()
        height = self.dialog.winfo_height()
        x = (self.dialog.winfo_screenwidth() // 2) - (width // 2)
        y = (self.dialog.winfo_screenheight() // 2) - (height // 2)
        self.dialog.geometry(f'+{x}+{y}')

    def ok(self):
        field_name = self.field_var.get()
        if not field_name:
            messagebox.showerror("错误", "请选择监控指标", parent=self.dialog)
            return
        operator = self.operator_var.get()
        if not operator:
            messagebox.showerror("错误", "请选择运算符", parent=self.dialog)
            return
        try:
            value = float(self.value_entry.get())
        except ValueError:
            messagebox.showerror("错误", "阈值必须是数字", parent=self.dialog)
            return
        for item in MONITOR_FIELDS:
            if item["name"] == field_name:
                direction = item.get("direction")
                if direction in ("up", "down") and value <= 0:
                    messagebox.showerror("错误", "涨幅/跌幅阈值必须为正数", parent=self.dialog)
                    return
                field = item["field"]
                break
        else:
            return

        note = self.note_entry.get().strip()
        enabled = self.enabled_var.get()
        self.result = MonitorCondition(field, operator, value, note, enabled)
        self.dialog.destroy()

    def cancel(self):
        self.result = None
        self.dialog.destroy()

# ==================== 设置对话框 ====================
class SettingsDialog:
    def __init__(self, parent, current_interval):
        self.parent = parent
        self.current_interval = current_interval
        self.result = None
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("监控设置")
        self.dialog.geometry("350x150")
        self.dialog.configure(bg=BG_COLOR)
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self.create_widgets()
        self.center_dialog()

    def create_widgets(self):
        frame = tk.Frame(self.dialog, bg=BG_COLOR, padx=20, pady=20)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(frame, text="监控间隔 (秒):", bg=BG_COLOR, fg=FG_COLOR, font=FONT).grid(row=0, column=0, sticky=tk.W, pady=5)
        self.interval_var = tk.IntVar(value=self.current_interval)
        tk.Spinbox(frame, from_=1, to=60, textvariable=self.interval_var, width=10,
                   bg=ENTRY_BG, fg=FG_COLOR, font=FONT).grid(row=0, column=1, padx=5, sticky=tk.W)

        btn_frame = tk.Frame(frame, bg=BG_COLOR)
        btn_frame.grid(row=1, column=0, columnspan=2, pady=20)

        tk.Button(btn_frame, text="确定", command=self.ok, bg=BTN_BG, fg=FG_COLOR,
                  activebackground=BTN_ACTIVE, relief=tk.FLAT, font=FONT, width=8).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="取消", command=self.cancel, bg=BTN_BG, fg=FG_COLOR,
                  activebackground=BTN_ACTIVE, relief=tk.FLAT, font=FONT, width=8).pack(side=tk.LEFT, padx=5)

    def center_dialog(self):
        self.dialog.update_idletasks()
        width = self.dialog.winfo_width()
        height = self.dialog.winfo_height()
        x = (self.dialog.winfo_screenwidth() // 2) - (width // 2)
        y = (self.dialog.winfo_screenheight() // 2) - (height // 2)
        self.dialog.geometry(f'+{x}+{y}')

    def ok(self):
        self.result = self.interval_var.get()
        self.dialog.destroy()

    def cancel(self):
        self.result = None
        self.dialog.destroy()

# ==================== GUI 主应用 ====================
class MonitorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("通用股票监控系统 - 最终版")
        self.root.geometry("1600x950")
        self.root.minsize(1500, 850)
        self.root.configure(bg=BG_COLOR)
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        self.toast_window = None
        self.manager = MonitorManager()
        self.monitor_thread = MonitorThread(self.manager, self)
        self.monitor_thread.start()

        self.current_stock = None
        self.updating_paused = False
        self.analyzing = False      # AI分析防抖

        self.load_settings()
        self.setup_styles()
        self.create_widgets()
        self.refresh_stock_list()

        os.makedirs(STRATEGY_DIR, exist_ok=True)

    def load_settings(self):
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                    settings = json.load(f)
                    interval = settings.get("interval", 1)
                    self.monitor_thread.set_interval(interval)
            except:
                pass

    def save_settings(self, interval):
        try:
            with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
                json.dump({"interval": interval}, f)
        except:
            pass

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', background=BG_COLOR, foreground=FG_COLOR, font=FONT)
        style.configure('Treeview', background=TREE_BG, foreground=TREE_FG, fieldbackground=TREE_BG, rowheight=25)
        style.map('Treeview', background=[('selected', HIGHLIGHT)])
        style.configure('Treeview.Heading', background=HEADING_BG, foreground=HEADING_FG, font=FONT_BOLD)
        style.configure('TButton', background=BTN_BG, foreground=FG_COLOR, borderwidth=1, font=FONT)
        style.map('TButton', background=[('active', BTN_ACTIVE), ('pressed', BTN_ACTIVE)])
        style.configure('TLabel', background=BG_COLOR, foreground=FG_COLOR)
        style.configure('TLabelframe', background=BG_COLOR, foreground=FG_COLOR)
        style.configure('TLabelframe.Label', background=BG_COLOR, foreground=FG_COLOR, font=FONT_BOLD)

    def show_toast(self, message, duration=3):
        """右下角半透明弹窗"""
        if self.toast_window:
            try:
                self.toast_window.destroy()
            except:
                pass
        toast = tk.Toplevel(self.root)
        toast.overrideredirect(True)
        toast.attributes('-alpha', 0.9)
        toast.attributes('-topmost', True)
        toast.takefocus = 0
        toast.configure(bg='#333333')
        frame = tk.Frame(toast, bg='#333333', padx=20, pady=15)
        frame.pack()
        label = tk.Label(frame, text=message, bg='#333333', fg='white',
                         font=('微软雅黑', 11), wraplength=280, justify=tk.LEFT)
        label.pack()
        toast.update_idletasks()
        width = toast.winfo_width()
        height = toast.winfo_height()
        screen_width = toast.winfo_screenwidth()
        screen_height = toast.winfo_screenheight()
        x = screen_width - width - 30
        y = screen_height - height - 60
        toast.geometry(f"+{x}+{y}")
        toast.after(duration * 1000, toast.destroy)
        self.toast_window = toast

    def create_widgets(self):
        # 顶部工具栏
        toolbar = ttk.Frame(self.root)
        toolbar.pack(fill=tk.X, padx=10, pady=10)

        ttk.Button(toolbar, text="➕ 添加股票", command=self.add_stock, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="✏️ 编辑股票", command=self.edit_stock, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="🗑️ 删除股票", command=self.delete_stock, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="📥 批量导入", command=self.import_stocks, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="📤 导出配置", command=self.export_config, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="⚙️ 设置", command=self.open_settings, width=8).pack(side=tk.LEFT, padx=2)
        self.ai_button = ttk.Button(toolbar, text="🤖 AI分析", command=self.on_ai_analyze, width=10)
        self.ai_button.pack(side=tk.LEFT, padx=2)

        self.status_label = ttk.Label(toolbar, text="监控运行中", foreground="#4CAF50")
        self.status_label.pack(side=tk.RIGHT, padx=10)

        # 主内容区：左右分割
        paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # 左侧股票列表
        left_frame = ttk.Frame(paned)
        paned.add(left_frame, weight=1)

        left_header = ttk.Frame(left_frame)
        left_header.pack(fill=tk.X, pady=5)
        ttk.Label(left_header, text="📋 股票列表", font=FONT_BOLD).pack(side=tk.LEFT, pady=5)

        tree_frame = ttk.Frame(left_frame)
        tree_frame.pack(fill=tk.BOTH, expand=True)

        # 增加成交额和换手率列
        columns = ('code', 'name', 'market', 'conditions', 'last_price', 'change', 'amount', 'turnover')
        self.stock_tree = ttk.Treeview(tree_frame, columns=columns, show='headings', selectmode='browse', height=20)
        self.stock_tree.heading('code', text='代码')
        self.stock_tree.heading('name', text='名称')
        self.stock_tree.heading('market', text='市场')
        self.stock_tree.heading('conditions', text='条件数')
        self.stock_tree.heading('last_price', text='最新价')
        self.stock_tree.heading('change', text='涨跌幅%')
        self.stock_tree.heading('amount', text='成交额')
        self.stock_tree.heading('turnover', text='换手率%')

        # 设置列宽
        self.stock_tree.column('code', width=100, anchor='center')
        self.stock_tree.column('name', width=100)
        self.stock_tree.column('market', width=60, anchor='center')
        self.stock_tree.column('conditions', width=70, anchor='center')
        self.stock_tree.column('last_price', width=80, anchor='center')
        self.stock_tree.column('change', width=80, anchor='center')
        self.stock_tree.column('amount', width=100, anchor='center')
        self.stock_tree.column('turnover', width=80, anchor='center')

        v_scroll = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.stock_tree.yview)
        self.stock_tree.configure(yscrollcommand=v_scroll.set)
        self.stock_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.stock_tree.bind('<<TreeviewSelect>>', self.on_stock_selected)

        self.stock_tree.tag_configure('up', foreground=UP_COLOR)
        self.stock_tree.tag_configure('down', foreground=DOWN_COLOR)
        self.stock_tree.tag_configure('flat', foreground=FLAT_COLOR)

        # 右侧条件管理
        right_frame = ttk.Frame(paned)
        paned.add(right_frame, weight=1)

        right_header = ttk.Frame(right_frame)
        right_header.pack(fill=tk.X, pady=5)
        ttk.Label(right_header, text="📝 监控条件", font=FONT_BOLD).pack(side=tk.LEFT, pady=5)

        cond_btn_frame = ttk.Frame(right_header)
        cond_btn_frame.pack(side=tk.RIGHT)
        ttk.Button(cond_btn_frame, text="➕ 添加", command=self.add_condition, width=8).pack(side=tk.LEFT, padx=2, pady=5)
        ttk.Button(cond_btn_frame, text="✏️ 编辑", command=self.edit_condition, width=8).pack(side=tk.LEFT, padx=2, pady=5)
        ttk.Button(cond_btn_frame, text="🗑️ 删除", command=self.delete_condition, width=8).pack(side=tk.LEFT, padx=2, pady=5)
        ttk.Button(cond_btn_frame, text="🔛 启用/禁用", command=self.toggle_condition, width=10).pack(side=tk.LEFT, padx=2, pady=5)

        cond_tree_frame = ttk.Frame(right_frame)
        cond_tree_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        cond_columns = ('field', 'operator', 'threshold', 'current', 'note', 'status')
        self.cond_tree = ttk.Treeview(cond_tree_frame, columns=cond_columns, show='headings', selectmode='browse', height=20)
        self.cond_tree.heading('field', text='指标')
        self.cond_tree.heading('operator', text='运算符')
        self.cond_tree.heading('threshold', text='阈值')
        self.cond_tree.heading('current', text='当前值')
        self.cond_tree.heading('note', text='备注')
        self.cond_tree.heading('status', text='状态')
        self.cond_tree.column('field', width=120)
        self.cond_tree.column('operator', width=80, anchor='center')
        self.cond_tree.column('threshold', width=100)
        self.cond_tree.column('current', width=100)
        self.cond_tree.column('note', width=150)
        self.cond_tree.column('status', width=80, anchor='center')

        cond_v_scroll = ttk.Scrollbar(cond_tree_frame, orient=tk.VERTICAL, command=self.cond_tree.yview)
        self.cond_tree.configure(yscrollcommand=cond_v_scroll.set)
        self.cond_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        cond_v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.cond_tree.bind('<Double-1>', lambda e: self.edit_condition())

        # 底部日志区域
        log_frame = ttk.LabelFrame(self.root, text="📋 运行日志", padding=5)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.log_text = scrolledtext.ScrolledText(log_frame, height=6, font=('Consolas', 9), wrap=tk.WORD,
                                                   bg='#1e1e1e', fg='#d4d4d4')
        self.log_text.pack(fill=tk.BOTH, expand=True)

        # 底部状态栏
        bottom_frame = ttk.Frame(self.root)
        bottom_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=5)

        self.time_label = ttk.Label(bottom_frame, text="", font=FONT_SMALL)
        self.time_label.pack(side=tk.LEFT)

        self.stats_label = ttk.Label(bottom_frame, text="", font=FONT_SMALL)
        self.stats_label.pack(side=tk.RIGHT)

        # 启动定期更新
        self.after_id = self.root.after(1000, self.periodic_update)

    def periodic_update(self):
        if self.updating_paused:
            self.after_id = self.root.after(1000, self.periodic_update)
            return
        self.refresh_stock_list()
        self.refresh_log()
        self.after_id = self.root.after(1000, self.periodic_update)

    def refresh_stock_list(self):
        if self.updating_paused:
            return
        selected_code = None
        selected = self.stock_tree.selection()
        if selected:
            selected_code = self.stock_tree.item(selected[0], 'values')[0]

        for item in self.stock_tree.get_children():
            self.stock_tree.delete(item)

        items = self.manager.get_items()
        new_selected = None
        for item in items:
            data = item.last_data
            if data:
                price = data.get('price')
                change = data.get('change_percent')
                amount = data.get('amount')
                turnover = data.get('turnover')
                if price is not None:
                    price_str = f"{price:.2f}"
                    if change is not None:
                        if change > 0:
                            change_str = f"+{change:.2f}%"
                            tag = 'up'
                        elif change < 0:
                            change_str = f"{change:.2f}%"
                            tag = 'down'
                        else:
                            change_str = "0.00%"
                            tag = 'flat'
                    else:
                        change_str = "--"
                        tag = 'flat'
                else:
                    price_str = "--"
                    change_str = "--"
                    tag = 'flat'

                # 格式化成交额和换手率
                amount_str = format_amount(amount) if amount is not None else "--"
                turnover_str = f"{turnover:.2f}%" if turnover is not None else "--"
            else:
                price_str = "--"
                change_str = "--"
                amount_str = "--"
                turnover_str = "--"
                tag = 'flat'

            values = (
                item.stock_code,
                item.stock_name if item.stock_name else "--",
                item.market.upper(),
                len(item.conditions),
                price_str,
                change_str,
                amount_str,
                turnover_str
            )
            row_id = self.stock_tree.insert('', tk.END, values=values, tags=(tag,), iid=item.stock_code)
            if item.stock_code == selected_code:
                new_selected = row_id

        if new_selected:
            self.stock_tree.selection_set(new_selected)
            self.stock_tree.focus(new_selected)
            self.on_stock_selected(None)

    def on_stock_selected(self, event):
        # 如果正在编辑，不处理选择事件，避免干扰
        if self.updating_paused:
            return
        selected = self.stock_tree.selection()
        if not selected:
            self.current_stock = None
            self.update_condition_tree()
            return
        stock_code = self.stock_tree.item(selected[0], 'values')[0]
        for item in self.manager.get_items():
            if item.stock_code == stock_code:
                self.current_stock = item
                break
        self.update_condition_tree()

    def update_condition_tree(self):
        # 保存当前选中的行索引
        selected_indices = []
        selected_items = self.cond_tree.selection()
        for item in selected_items:
            try:
                idx = self.cond_tree.index(item)
                selected_indices.append(idx)
            except:
                pass

        for item in self.cond_tree.get_children():
            self.cond_tree.delete(item)

        if not self.current_stock:
            return

        # 重建树
        for cond in self.current_stock.conditions:
            field_name = FIELD_TO_NAME.get(cond.field, cond.field)
            if FIELD_DIRECTION.get(cond.field) in ("up", "down"):
                threshold_str = f"{cond.value:.{FIELD_PRECISION.get(cond.field,2)}f}{FIELD_UNIT.get(cond.field,'')}"
            else:
                threshold_str = format_value(cond.field, cond.value)

            real_field = FIELD_REAL.get(cond.field, cond.field)
            current_val = self.current_stock.last_data.get(real_field)
            if current_val is not None:
                direction = FIELD_DIRECTION.get(cond.field)
                if direction == "up":
                    if current_val > 0:
                        current_str = f"+{current_val:.2f}%"
                    else:
                        current_str = f"{current_val:.2f}%"
                elif direction == "down":
                    if current_val < 0:
                        current_str = f"{current_val:.2f}%"
                    else:
                        current_str = f"+{current_val:.2f}%"
                else:
                    current_str = format_value(cond.field, current_val)
            else:
                current_str = "--"

            status = "启用" if cond.enabled else "禁用"
            operator_display = OPERATOR_MAP.get(cond.operator, cond.operator)
            # 使用对象 id 作为唯一标识
            cond_iid = str(id(cond))
            self.cond_tree.insert('', tk.END, iid=cond_iid, values=(
                field_name,
                operator_display,
                threshold_str,
                current_str,
                cond.note,
                status
            ), tags=(cond,))

        # 恢复选中
        for idx in selected_indices:
            if idx < len(self.cond_tree.get_children()):
                item_id = self.cond_tree.get_children()[idx]
                self.cond_tree.selection_add(item_id)
                self.cond_tree.focus(item_id)

    def update_display(self, item):
        if self.updating_paused:
            return
        self.refresh_stock_list()
        if self.current_stock and self.current_stock.stock_code == item.stock_code:
            self.update_condition_tree()

    def update_status_bar(self):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        stock_count = len(self.manager.get_items())
        interval = self.monitor_thread.interval
        self.time_label.config(text=f"时间: {now}")
        self.stats_label.config(text=f"监控股票数: {stock_count} | 间隔: {interval}秒")
        self.root.after(1000, self.update_status_bar)

    def refresh_log(self):
        if not os.path.exists(LOG_FILE):
            self.log_text.delete(1.0, tk.END)
            self.log_text.insert(tk.END, "日志文件不存在")
            return
        try:
            with open(LOG_FILE, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                last_lines = lines[-50:]
                self.log_text.delete(1.0, tk.END)
                for line in last_lines:
                    self.log_text.insert(tk.END, line)
                self.log_text.see(tk.END)
        except Exception as e:
            self.log_text.delete(1.0, tk.END)
            self.log_text.insert(tk.END, f"读取日志失败: {e}")

    def get_selected_stock_index(self) -> Optional[int]:
        selected = self.stock_tree.selection()
        if not selected:
            return None
        stock_code = self.stock_tree.item(selected[0], 'values')[0]
        for i, item in enumerate(self.manager.get_items()):
            if item.stock_code == stock_code:
                return i
        return None

    def get_selected_condition(self) -> Optional[MonitorCondition]:
        if not self.current_stock:
            return None
        selected = self.cond_tree.selection()
        if not selected:
            return None
        selected_iid = selected[0]  # 唯一选中的行ID
        # 通过 iid 匹配条件对象（iid 是对象的内存地址字符串）
        for cond in self.current_stock.conditions:
            if str(id(cond)) == selected_iid:
                return cond
        return None

    # ========== 股票管理 ==========
    def add_stock(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("添加股票")
        dialog.geometry("450x350")
        dialog.resizable(False, False)
        dialog.configure(bg=BG_COLOR)
        dialog.transient(self.root)
        dialog.grab_set()
        self.center_dialog(dialog)

        main_frame = ttk.Frame(dialog, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="股票代码:", font=FONT).grid(row=0, column=0, padx=10, pady=10, sticky=tk.W)
        code_entry = ttk.Entry(main_frame, width=20, font=FONT)
        code_entry.grid(row=0, column=1, padx=10, pady=10, sticky=tk.W)
        ttk.Label(main_frame, text="例如: 002786", font=FONT_SMALL, foreground='gray').grid(row=0, column=2, padx=5, sticky=tk.W)

        ttk.Label(main_frame, text="股票名称:", font=FONT).grid(row=1, column=0, padx=10, pady=10, sticky=tk.W)
        name_entry = ttk.Entry(main_frame, width=20, font=FONT)
        name_entry.grid(row=1, column=1, padx=10, pady=10, sticky=tk.W)

        ttk.Label(main_frame, text="市场 (留空自动识别):", font=FONT).grid(row=2, column=0, padx=10, pady=10, sticky=tk.W)
        market_var = tk.StringVar()
        market_combo = ttk.Combobox(main_frame, textvariable=market_var, values=['sh', 'sz', '自动识别'], width=17)
        market_combo.set('自动识别')
        market_combo.grid(row=2, column=1, padx=10, pady=10, sticky=tk.W)

        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=3, column=0, columnspan=3, pady=20)

        def do_add():
            code = code_entry.get().strip()
            if not code:
                messagebox.showerror("错误", "股票代码不能为空", parent=dialog)
                return
            name = name_entry.get().strip()
            market = market_var.get()
            if market == '自动识别':
                market = ''
            elif market not in ['sh', 'sz']:
                messagebox.showerror("错误", "市场必须是 sh 或 sz", parent=dialog)
                return
            try:
                new_item = StockMonitorItem(stock_code=code, stock_name=name, market=market)
                self.manager.add_item(new_item)
            except ValueError as e:
                messagebox.showerror("错误", str(e), parent=dialog)
                return
            dialog.destroy()
            self.refresh_stock_list()
            messagebox.showinfo("成功", f"股票 {code} 添加成功")

        ttk.Button(btn_frame, text="确定", command=do_add, width=10).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="取消", command=dialog.destroy, width=10).pack(side=tk.LEFT, padx=10)

    def edit_stock(self):
        idx = self.get_selected_stock_index()
        if idx is None:
            messagebox.showwarning("警告", "请先选择一个股票")
            return
        item = self.manager.get_items()[idx]

        self.updating_paused = True

        dialog = tk.Toplevel(self.root)
        dialog.title(f"编辑股票 - {item.stock_code}")
        dialog.geometry("450x350")
        dialog.resizable(False, False)
        dialog.configure(bg=BG_COLOR)
        dialog.transient(self.root)
        dialog.grab_set()
        self.center_dialog(dialog)

        main_frame = ttk.Frame(dialog, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="股票代码:", font=FONT).grid(row=0, column=0, padx=10, pady=10, sticky=tk.W)
        code_var = tk.StringVar(value=item.stock_code)
        code_entry = ttk.Entry(main_frame, width=20, font=FONT, textvariable=code_var, state='readonly')
        code_entry.grid(row=0, column=1, padx=10, pady=10, sticky=tk.W)

        ttk.Label(main_frame, text="股票名称:", font=FONT).grid(row=1, column=0, padx=10, pady=10, sticky=tk.W)
        name_var = tk.StringVar(value=item.stock_name)
        name_entry = ttk.Entry(main_frame, width=20, font=FONT, textvariable=name_var)
        name_entry.grid(row=1, column=1, padx=10, pady=10, sticky=tk.W)

        ttk.Label(main_frame, text="市场 (留空自动识别):", font=FONT).grid(row=2, column=0, padx=10, pady=10, sticky=tk.W)
        market_var = tk.StringVar(value=item.market if item.market else '自动识别')
        market_combo = ttk.Combobox(main_frame, textvariable=market_var, values=['sh', 'sz', '自动识别'], width=17)
        market_combo.grid(row=2, column=1, padx=10, pady=10, sticky=tk.W)

        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=3, column=0, columnspan=3, pady=20)

        def do_edit():
            new_name = name_var.get().strip()
            new_market = market_var.get()
            if new_market == '自动识别':
                new_market = ''
            elif new_market not in ['sh', 'sz']:
                messagebox.showerror("错误", "市场必须是 sh 或 sz", parent=dialog)
                return
            item.stock_name = new_name
            item.market = new_market
            self.manager.update_item(idx, item)
            dialog.destroy()
            self.refresh_stock_list()
            messagebox.showinfo("成功", "股票信息已更新")
            self.updating_paused = False

        def on_cancel():
            dialog.destroy()
            self.updating_paused = False

        ttk.Button(btn_frame, text="保存", command=do_edit, width=10).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="取消", command=on_cancel, width=10).pack(side=tk.LEFT, padx=10)

    def delete_stock(self):
        idx = self.get_selected_stock_index()
        if idx is None:
            messagebox.showwarning("警告", "请先选择一个股票")
            return
        item = self.manager.get_items()[idx]
        if messagebox.askyesno("确认删除", f"确定要删除股票 {item.stock_code} 吗？\n所有监控条件将被一并删除！"):
            self.manager.remove_item(idx)
            self.current_stock = None
            self.refresh_stock_list()
            self.update_condition_tree()

    def import_stocks(self):
        file_path = filedialog.askopenfilename(title="选择导入文件", filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        if not file_path:
            return
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            count = 0
            for line in lines:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                parts = line.split(',')
                if len(parts) >= 1:
                    code = parts[0].strip()
                    name = parts[1].strip() if len(parts) > 1 else ""
                    market = parts[2].strip() if len(parts) > 2 else ""
                    if market not in ['sh', 'sz']:
                        market = ""
                    exists = any(item.stock_code == code for item in self.manager.get_items())
                    if not exists:
                        new_item = StockMonitorItem(stock_code=code, stock_name=name, market=market)
                        self.manager.add_item(new_item)
                        count += 1
            self.refresh_stock_list()
            messagebox.showinfo("导入完成", f"成功导入 {count} 个股票")
        except Exception as e:
            messagebox.showerror("错误", f"导入失败: {e}")

    def export_config(self):
        file_path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON files", "*.json")])
        if not file_path:
            return
        try:
            data = [item.to_dict() for item in self.manager.get_items()]
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("导出成功", f"已导出 {len(data)} 个股票配置")
        except Exception as e:
            messagebox.showerror("错误", f"导出失败: {e}")

    def open_settings(self):
        dlg = SettingsDialog(self.root, self.monitor_thread.interval)
        self.root.wait_window(dlg.dialog)
        if dlg.result:
            self.monitor_thread.set_interval(dlg.result)
            self.save_settings(dlg.result)

    # ========== 条件管理 ==========
    def add_condition(self):
        if not self.current_stock:
            messagebox.showwarning("警告", "请先选择一个股票")
            return
        self.updating_paused = True
        dlg = ConditionEditDialog(self.root, "添加监控条件")
        self.root.wait_window(dlg.dialog)
        if dlg.result:
            self.current_stock.conditions.append(dlg.result)
            idx = self.get_selected_stock_index()
            if idx is not None:
                self.manager.update_item(idx, self.current_stock)
            self.update_condition_tree()
            self.refresh_stock_list()
        self.updating_paused = False

    def edit_condition(self):
        if not self.current_stock:
            return
        cond = self.get_selected_condition()
        if not cond:
            messagebox.showwarning("警告", "请先选择一个条件")
            return
        self.updating_paused = True
        dlg = ConditionEditDialog(self.root, "编辑监控条件", cond)
        self.root.wait_window(dlg.dialog)
        if dlg.result:
            idx_stock = self.get_selected_stock_index()
            if idx_stock is not None:
                for i, c in enumerate(self.current_stock.conditions):
                    if c is cond:
                        self.current_stock.conditions[i] = dlg.result
                        break
                self.manager.update_item(idx_stock, self.current_stock)
            self.update_condition_tree()
            self.refresh_stock_list()
        self.updating_paused = False

    def delete_condition(self):
        if not self.current_stock:
            return
        cond = self.get_selected_condition()
        if not cond:
            messagebox.showwarning("警告", "请先选择一个条件")
            return
        if messagebox.askyesno("确认删除", "确定要删除选中的监控条件吗？"):
            self.current_stock.conditions.remove(cond)
            idx_stock = self.get_selected_stock_index()
            if idx_stock is not None:
                self.manager.update_item(idx_stock, self.current_stock)
            self.update_condition_tree()
            self.refresh_stock_list()

    def toggle_condition(self):
        if not self.current_stock:
            return
        cond = self.get_selected_condition()
        if not cond:
            messagebox.showwarning("警告", "请先选择一个条件")
            return
        cond.enabled = not cond.enabled
        idx_stock = self.get_selected_stock_index()
        if idx_stock is not None:
            self.manager.update_item(idx_stock, self.current_stock)
        self.update_condition_tree()

    # ========== 条件触发处理 ==========
    def on_condition_trigger(self, item: StockMonitorItem, cond: MonitorCondition):
        """条件触发时的处理：弹窗、生成策略、记录日志"""
        # 如果正在编辑，不进行任何可能影响当前对象的操作
        if self.updating_paused:
            return

        if FIELD_DIRECTION.get(cond.field) == "up":
            val_display = f"+{item.last_data['change_percent']:.2f}%"
        elif FIELD_DIRECTION.get(cond.field) == "down":
            val_display = f"{item.last_data['change_percent']:.2f}%"
        else:
            val_display = format_value(cond.field, item.last_data.get(FIELD_REAL.get(cond.field, cond.field)))

        msg = (f"{item.stock_code} {item.stock_name or ''}\n"
               f"{cond.description()}\n"
               f"当前值: {val_display}")
        if cond.note:
            msg += f"\n备注: {cond.note}"

        self.show_toast(msg, 3)
        log_msg = f"[{datetime.now().strftime('%H:%M:%S')}] 触发: {item.stock_code} {cond.description()}"
        print(log_msg)
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(log_msg + "\n")

        if cond.field == 'price':
            self.add_strategy_condition(item, cond)

        # 更新配置状态并保存
        self.manager.save_item(item)

    def add_strategy_condition(self, item: StockMonitorItem, cond: MonitorCondition):
        """生成策略文件"""
        file_path = os.path.join(STRATEGY_DIR, f"{item.stock_code}.json")
        chinese_op = CHINESE_OP_MAP.get(cond.operator, cond.operator)
        if cond.operator in ('<=', '<'):
            action = 'buy'
        elif cond.operator in ('>=', '>'):
            action = 'sell'
        else:
            action = 'buy'

        new_entry = {
            "id": "",
            "type": "stock_price",
            "action": action,
            "stock_code": item.stock_code,
            "operator": chinese_op,
            "value": cond.value,
            "price": cond.value,
            "quantity": 100,
            "status": "pending",
            "time": None
        }

        if os.path.exists(file_path):
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            except:
                data = {"code": item.stock_code, "market": item.market, "cooldown": 60, "conditions": []}
        else:
            data = {"code": item.stock_code, "market": item.market, "cooldown": 60, "conditions": []}

        next_id = len(data["conditions"]) + 1
        new_entry["id"] = f"cond_{next_id}"
        data["conditions"].append(new_entry)

        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"策略已添加至 {file_path}")
        except Exception as e:
            print(f"写入策略文件失败: {e}")

    # ========== AI分析功能 ==========
    def on_ai_analyze(self):
        if self.analyzing:
            self.show_toast("正在分析中，请稍候...")
            return

        item = self.get_selected_item()
        if item is None:
            messagebox.showwarning("提示", "请先选择一个股票")
            return

        self.analyzing = True
        self.ai_button.config(state=tk.DISABLED)
        self.status_label.config(text="正在分析...", foreground="#FFA500")
        thread = threading.Thread(target=self._ai_analyze_thread, args=(item,))
        thread.daemon = True
        thread.start()

    def get_selected_item(self) -> Optional[StockMonitorItem]:
        idx = self.get_selected_stock_index()
        if idx is None:
            return None
        return self.manager.get_items()[idx]

    def _ai_analyze_thread(self, item: StockMonitorItem):
        fundamentals = get_stock_fundamentals(item.stock_code)
        # 可扩展获取均线和历史极值，但简化版暂不实现

        context = f"股票代码：{item.stock_code}\n股票名称：{item.stock_name}\n"

        if fundamentals:
            context += f"当前价格：{fundamentals.get('price', 0):.2f}元\n"
            context += f"市盈率(PE)：{fundamentals.get('pe', 0):.2f}\n"
            context += f"市净率(PB)：{fundamentals.get('pb', 0):.2f}\n"
            context += f"市值：{fundamentals.get('market_cap', 0):.2f}亿元\n"
            context += f"换手率：{fundamentals.get('turnover', 0):.2f}%\n"
            context += f"当日最高：{fundamentals.get('high', 0):.2f}元\n"
            context += f"当日最低：{fundamentals.get('low', 0):.2f}元\n"

        result = analyze_stock_with_deepseek(DEEPSEEK_API_KEY, item.stock_code, item.stock_name, context)
        self.root.after(0, self._show_ai_result, result)

    def _show_ai_result(self, result: dict):
        """显示AI分析结果，采用参考代码的详细中文格式"""
        self.analyzing = False
        self.ai_button.config(state=tk.NORMAL)
        self.status_label.config(text="监控运行中", foreground="#4CAF50")

        if not result["success"]:
            messagebox.showerror("分析失败", f"错误: {result.get('error')}\n类型: {result.get('error_type')}")
            return

        win = tk.Toplevel(self.root)
        win.title("AI 分析结果")
        win.geometry("900x700")
        win.configure(bg=BG_COLOR)
        win.transient(self.root)
        win.grab_set()

        title_frame = tk.Frame(win, bg=BG_COLOR)
        title_frame.pack(fill=tk.X, padx=10, pady=10)

        tk.Label(title_frame, text="分析结果", font=FONT_BOLD, fg=FG_COLOR, bg=BG_COLOR).pack(side=tk.LEFT)

        def copy_to_clipboard():
            content = text_widget.get("1.0", tk.END).strip()
            win.clipboard_clear()
            win.clipboard_append(content)
            win.update()
            tk.messagebox.showinfo("复制成功", "内容已复制到剪贴板")

        tk.Button(title_frame, text="复制", command=copy_to_clipboard,
                  bg=BTN_BG, fg=FG_COLOR, activebackground=BTN_ACTIVE,
                  relief=tk.FLAT, bd=1, font=FONT).pack(side=tk.RIGHT)

        text_frame = tk.Frame(win, bg=BG_COLOR)
        text_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        text_widget = scrolledtext.ScrolledText(
            text_frame, wrap=tk.WORD, bg=ENTRY_BG, fg=FG_COLOR,
            insertbackground=FG_COLOR, font=('Consolas', 10)
        )
        text_widget.pack(fill=tk.BOTH, expand=True)

        if result.get("data"):
            data = result["data"]
            lines = []
            lines.append(f"股票代码：{data.get('stock_code', 'N/A')}")
            lines.append(f"股票名称：{data.get('stock_name', 'N/A')}")
            lines.append(f"分析日期：{data.get('analysis_date', 'N/A')}")
            lines.append("")
            lines.append("【基本面分析】")
            fa = data.get('fundamental_analysis', {})
            lines.append(f"  财务健康：{fa.get('financial_health', 'N/A')}")
            lines.append(f"  盈利能力：{fa.get('profitability', 'N/A')}")
            lines.append(f"  股东减持：{fa.get('shareholder_reduction', 'N/A')}")
            lines.append(f"  业绩表现：{fa.get('performance', 'N/A')}")
            lines.append(f"  盈亏情况：{fa.get('profit_loss', 'N/A')}")
            lines.append(f"  市值：{fa.get('market_cap', 'N/A')}")
            lines.append(f"  行业趋势：{fa.get('industry_trend', 'N/A')}")
            lines.append(f"  行业排名：{fa.get('industry_ranking', 'N/A')}")
            lines.append(f"  行业龙头及前三：{fa.get('industry_top', 'N/A')}")
            lines.append(f"  是否龙头：{fa.get('is_leader', 'N/A')}")
            lines.append(f"  评分：{fa.get('score', 'N/A')}")
            lines.append("")
            lines.append("【技术面分析】")
            ta = data.get('technical_analysis', {})
            lines.append(f"  趋势：{ta.get('trend', 'N/A')}")
            lines.append(f"  支撑位：{ta.get('support_level', 'N/A')}")
            lines.append(f"  压力位：{ta.get('resistance_level', 'N/A')}")
            lines.append(f"  股价位置：{ta.get('price_position', 'N/A')}")
            lines.append(f"  均线信号：{ta.get('ma_signals', 'N/A')}")
            lines.append(f"  周期位置：{ta.get('position_details', 'N/A')}")
            lines.append(f"  评分：{ta.get('score', 'N/A')}")
            lines.append("")
            lines.append("【短线分析（1-3个月）】")
            st = data.get('short_term', {})
            lines.append(f"  买入区间：{st.get('buy_range', 'N/A')}")
            lines.append(f"  目标价：{st.get('target_price', 'N/A')}")
            lines.append(f"  止损价：{st.get('stop_loss', 'N/A')}")
            lines.append(f"  是否适合买入：{st.get('suitability', 'N/A')}")
            lines.append(f"  理由：{st.get('reason', 'N/A')}")
            lines.append(f"  行业增长率：{st.get('industry_growth', 'N/A')}")
            lines.append(f"  评分：{st.get('score', 'N/A')}")
            lines.append("")
            lines.append("【波段分析（1-6个月）】")
            sw = data.get('swing_term', {})
            lines.append(f"  买入区间：{sw.get('buy_range', 'N/A')}")
            lines.append(f"  目标价：{sw.get('target_price', 'N/A')}")
            lines.append(f"  止损价：{sw.get('stop_loss', 'N/A')}")
            lines.append(f"  是否适合买入：{sw.get('suitability', 'N/A')}")
            lines.append(f"  理由：{sw.get('reason', 'N/A')}")
            lines.append(f"  行业增长率：{sw.get('industry_growth', 'N/A')}")
            lines.append(f"  评分：{sw.get('score', 'N/A')}")
            lines.append("")
            lines.append("【长线分析（1-3年）】")
            lt = data.get('long_term', {})
            lines.append(f"  买入区间：{lt.get('buy_range', 'N/A')}")
            lines.append(f"  目标价：{lt.get('target_price', 'N/A')}")
            lines.append(f"  止损价：{lt.get('stop_loss', 'N/A')}")
            lines.append(f"  是否适合买入：{lt.get('suitability', 'N/A')}")
            lines.append(f"  理由：{lt.get('reason', 'N/A')}")
            lines.append(f"  行业增长率：{lt.get('industry_growth', 'N/A')}")
            lines.append(f"  评分：{lt.get('score', 'N/A')}")
            lines.append("")
            lines.append("【超长线分析（3-5年）】")
            ut = data.get('ultra_long_term', {})
            lines.append(f"  买入区间：{ut.get('buy_range', 'N/A')}")
            lines.append(f"  目标价：{ut.get('target_price', 'N/A')}")
            lines.append(f"  止损价：{ut.get('stop_loss', 'N/A')}")
            lines.append(f"  是否适合买入：{ut.get('suitability', 'N/A')}")
            lines.append(f"  理由：{ut.get('reason', 'N/A')}")
            lines.append(f"  行业增长率：{ut.get('industry_growth', 'N/A')}")
            lines.append(f"  评分：{ut.get('score', 'N/A')}")
            lines.append("")
            lines.append("【长期持有策略（5-10年）】")
            vt = data.get('very_long_term', {})
            lines.append(f"  买入区间：{vt.get('buy_range', 'N/A')}")
            lines.append(f"  目标价：{vt.get('target_price', 'N/A')}")
            lines.append(f"  止损价：{vt.get('stop_loss', 'N/A')}")
            lines.append(f"  是否适合长期持有：{vt.get('suitability', 'N/A')}")
            lines.append(f"  理由：{vt.get('reason', 'N/A')}")
            lines.append(f"  行业增长率：{vt.get('industry_growth', 'N/A')}")
            lines.append(f"  评分：{vt.get('score', 'N/A')}")
            lines.append("")
            lines.append("【风险因素】")
            risks = data.get('risk_factors', [])
            for i, r in enumerate(risks, 1):
                lines.append(f"  {i}. {r}")
            lines.append("")
            lines.append("【综合评级】")
            lines.append(f"  {data.get('overall_rating', 'N/A')}")
            lines.append("")
            lines.append("【总结】")
            lines.append(f"  {data.get('summary', 'N/A')}")

            content = "\n".join(lines)
            text_widget.insert(tk.END, content)
        elif result.get("raw_content"):
            text_widget.insert(tk.END, result["raw_content"])
        else:
            text_widget.insert(tk.END, "无返回内容")

        text_widget.config(state=tk.DISABLED)

        btn_frame = tk.Frame(win, bg=BG_COLOR)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)

        tk.Button(btn_frame, text="关闭", command=win.destroy,
                  bg=BTN_BG, fg=FG_COLOR, activebackground=BTN_ACTIVE,
                  relief=tk.FLAT, bd=1, font=FONT, width=10).pack(side=tk.RIGHT)

    def center_dialog(self, dialog):
        dialog.update_idletasks()
        width = dialog.winfo_width()
        height = dialog.winfo_height()
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        dialog.geometry(f'+{x}+{y}')

    def on_closing(self):
        if hasattr(self, 'after_id'):
            self.root.after_cancel(self.after_id)
        self.monitor_thread.stop()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = MonitorApp(root)
    root.mainloop()