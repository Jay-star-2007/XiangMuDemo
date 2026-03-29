#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
基金报告生成器 v4 (添加数据统计表格)
- 输入：src/fund_info.json
- 输出：
    - output/fund_report_<timestamp>.html （内嵌交互图表）
    - log/generate_report_<timestamp>.log
"""

import json
import os
import sys
import logging
from datetime import datetime
import pandas as pd
import numpy as np
# import webbrowser

# 路径配置
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__)) # 返回file所在目录的绝对路径
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
LOG_DIR = os.path.join(PROJECT_ROOT, "log")

os.makedirs(OUTPUT_DIR, exist_ok=True) # exist_ok=True：若目录已存在，则不报错
os.makedirs(LOG_DIR, exist_ok=True)

# now输出类似：2026-01-06 15:03:45.123456，只保留前面，输出类似20260106_150345
TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")

JSON_CONFIG_PATH = os.path.join(SCRIPT_DIR, "fund_info.json")
OUTPUT_HTML_PATH = os.path.join(OUTPUT_DIR, f"fund_report_{TIMESTAMP}.html")
LOG_FILE_PATH = os.path.join(LOG_DIR, f"generate_report_{TIMESTAMP}.log")

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    # 指定日志的输出目的地
    handlers=[
        logging.FileHandler(LOG_FILE_PATH, encoding="utf-8"),# 日志文件
        logging.StreamHandler(sys.stdout)# 控制台输出
    ]
)
logger = logging.getLogger(__name__)

#  1. 读取JSON配置 
def load_json_config(file_path):
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"配置文件不存在：{file_path}")
    # with是用于确保open安全的
    with open(file_path, "r", encoding="utf-8") as f: 
        return json.load(f)

#  2. 生成表格HTML片段 
def generate_table_html_snippet(config):
    left_group = config["left_group"]
    right_group = config["right_group"]

    # 解析左右两组数据，分离开放规则
    left_items = []  # [(key, value), ...]
    open_rule_value = None
    for item in left_group:
        key = list(item.keys())[0]
        value = item[key]
        if key == "开放规则":
            open_rule_value = value
        else:
            left_items.append((key, value))

    right_items = []  # [(key, value, extra), ...]  extra为None表示普通项
    for item in right_group:
        key = list(item.keys())[0]
        value = item[key]
        if isinstance(value, dict):
            part1 = value.get("value", "")
            part2 = value.get("unit") or value.get("date", "")
            right_items.append((key, part1, part2))  # 特殊项，有额外部分
        else:
            right_items.append((key, value, None))  # 普通项

    # 找到开放规则在左侧的插入位置（原本在第4个位置，索引3）
    open_rule_index = 3  # 开放规则在：基金管理人、基金托管人、风险等级之后

    # 生成表格行
    rows_html = ""
    left_idx = 0
    right_idx = 0
    row_count = 0

    while left_idx < len(left_items) or right_idx < len(right_items):
        # 检查是否需要插入开放规则行
        if open_rule_value is not None and row_count == open_rule_index:
            rows_html += f"""
    <tr>
        <td class="label-cell">开放规则</td>
        <td colspan="3" class="content">{open_rule_value}</td>
    </tr>"""
            row_count += 1
            continue

        # 获取左侧数据
        if left_idx < len(left_items):
            left_key, left_val = left_items[left_idx]
            left_idx += 1
        else:
            left_key, left_val = "", ""

        # 获取右侧数据
        if right_idx < len(right_items):
            right_key, right_val, right_extra = right_items[right_idx]
            right_idx += 1
        else:
            right_key, right_val, right_extra = "", "", None

        # 判断右侧是否为特殊项（有额外部分需要分开显示）
        if right_extra is not None:
            rows_html += f"""
    <tr>
        <td class="label-cell">{left_key}</td>
        <td class="value-cell">{left_val}</td>
        <td class="label-cell">{right_key}</td>
        <td class="value-cell">{right_val}<span class="extra-part">{right_extra}</span></td>
    </tr>"""
        else:
            rows_html += f"""
    <tr>
        <td class="label-cell">{left_key}</td>
        <td class="value-cell">{left_val}</td>
        <td class="label-cell">{right_key}</td>
        <td class="value-cell">{right_val}</td>
    </tr>"""
        row_count += 1

    table_title = config["table_title"]
    return f"""
<table class="main-table">
    <tr>
        <td class="title-cell" colspan="4">{table_title}</td>
    </tr>{rows_html}
</table>
"""

#  3. 数据生成函数：生成模拟基金数据（可后续替换为数据库接入）
def generate_fund_data():
    """生成模拟基金数据，包括日期、基金规模、净值表现、中证500和中证1000表现
    
    Returns:
        dict: 包含生成的数据
    """
    # 生成模拟数据
    dates = pd.date_range(start="2020-09", end="2025-12", freq='MS')
    n = len(dates)
    # 得到"2020-09", "2020-10", ..., "2025-12"列表
    date_strs = [d.strftime("%Y-%m") for d in dates]

    np.random.seed(42)
    # 基金规模，生成 n 个服从正态分布的随机数，均值 μ = 0，标准差 σ = 2000，cumsum：累加，cumulative sum
    fund_scale = 30000 + np.random.normal(0, 2000, n).cumsum()
    #模拟基金净值表现，.cumprod()：累乘
    nav_performance = (1 + np.random.normal(0.01, 0.03, n)).cumprod()
    # 中证500
    csi500 = (1 + np.random.normal(0.008, 0.04, n)).cumprod()
    # 中证1000
    csi1000 = (1 + np.random.normal(0.007, 0.05, n)).cumprod()
    
    logger.info("模拟基金数据生成完成")
    
    return {
        "dates": dates,
        "date_strs": date_strs,
        "fund_scale": fund_scale,
        "nav_performance": nav_performance,
        "csi500": csi500,
        "csi1000": csi1000
    }

#  4. 使用 pyecharts 生成图表 HTML 片段 
def generate_chart_html_snippet(data):
    from pyecharts import options as opts
    from pyecharts.charts import Line

    # 从数据字典中获取所需数据
    dates = data["dates"]
    date_strs = data["date_strs"]
    fund_scale = data["fund_scale"]
    nav_performance = data["nav_performance"]
    csi500 = data["csi500"]
    csi1000 = data["csi1000"]

    # 创建图表
    line = Line(init_opts=opts.InitOpts(width="100%", height="500px"))
    line.add_xaxis(date_strs)

    # 右 Y 轴：基金总规模（面积图）- 左右Y轴对换
    line.add_yaxis(
        "基金总规模（万元）",
        fund_scale.tolist(),
        yaxis_index=1, # 对应右侧Y轴
        color="#5470c6",
        areastyle_opts=opts.AreaStyleOpts(opacity=0.6, color="#5470c6"), # 启用面积填充
        label_opts=opts.LabelOpts(is_show=False), # 不显示数据点数值
        linestyle_opts=opts.LineStyleOpts(width=0),# 隐藏边框线，只留填充
        symbol="none",  # 隐藏数据点标记
    )

    # 左 Y 轴系列 - 左右Y轴对换
    line.add_yaxis(
        "净值表现",
        nav_performance.tolist(),
        yaxis_index=0, # 对应左侧Y轴
        color="red",
        label_opts=opts.LabelOpts(is_show=False),
        linestyle_opts=opts.LineStyleOpts(width=2),
        symbol="none",  # 隐藏数据点标记
    )
    # 中证500：蓝色实线
    line.add_yaxis(
        "中证500",
        csi500.tolist(),
        yaxis_index=0,
        color="blue",
        label_opts=opts.LabelOpts(is_show=False),
        linestyle_opts=opts.LineStyleOpts(width=2), # 实线
        symbol="none",  # 隐藏数据点标记
    )
    # 中证1000：灰色实线
    line.add_yaxis(
        "中证1000",
        csi1000.tolist(),
        yaxis_index=0,
        color="#888888", # 灰色
        label_opts=opts.LabelOpts(is_show=False),
        linestyle_opts=opts.LineStyleOpts(width=2), # 实线
        symbol="none",  # 隐藏数据点标记
    )

    # 全局配置：主 Y 轴（左轴）- 现在对应净值表现
    line.set_global_opts(
        # 移除图表内部标题，只保留页面上方的标题
        # title_opts=opts.TitleOpts(title="基金表现图表", pos_left="center"),
        # 提示框组件配置项，在鼠标移动到图表上时显示数据
        tooltip_opts=opts.TooltipOpts(trigger="axis"),
        # 图例组件配置项,在左侧
        legend_opts=opts.LegendOpts(pos_left="left"),
        xaxis_opts=opts.AxisOpts(type_="category", boundary_gap=False),
        yaxis_opts=opts.AxisOpts(
            type_="value",
            name="净值表现",
            name_location="middle",
            name_gap=50,
            name_textstyle_opts=opts.TextStyleOpts(color="red"),
            axislabel_opts=opts.LabelOpts(color="red"),
            splitline_opts=opts.SplitLineOpts(
                is_show=True, # 显示分割线
                linestyle_opts=opts.LineStyleOpts(type_="dashed", opacity=0.5)# 设置分割线为虚线并调整透明度
            ),
        ),
    )

    # 手动扩展第二个 Y 轴（右轴）- 现在对应基金规模
    line.extend_axis(
        yaxis=opts.AxisOpts(
            type_="value",
            name="基金总规模（万元）",
            name_location="middle",
            name_gap=60, # 增加间距，解决说明和数值重叠问题
            name_textstyle_opts=opts.TextStyleOpts(color="#5470c6"),
            axislabel_opts=opts.LabelOpts(color="#5470c6"),
            position="right",
        )
    )
    # 将图表对象转换为可嵌入 HTML 的字符串
    chart_html = line.render_embed()
    logger.info("pyecharts 图表 HTML 片段生成完成")
    return chart_html

#  4. 日期运算函数：计算特定时间范围的起止日期
def calculate_date_range(start_date, end_date, freq='MS'):
    """计算时间范围内的日期，用于收益率计算"""
    return pd.date_range(start=start_date, end=end_date, freq=freq)

#  5. 计算不同时间段的收益率
def calculate_period_returns(data):
    """计算不同时间段的收益率
    
    Args:
        data (dict): 包含基金数据的字典，格式如下：
            {
                "dates": pd.DatetimeIndex,  # 日期索引，每月第一天
                "nav_performance": np.ndarray,  # 基金净值表现，累计收益率
                "csi500": np.ndarray,  # 中证500累计收益率
                "csi1000": np.ndarray  # 中证1000累计收益率
            }
    
    Returns:
        list: 包含各时间段收益率的列表，每个元素为字典，格式如下：
            {
                "name": str,  # 统计指标名称
                "start_date": str,  # 开始日期，格式：YYYY/MM/DD
                "end_date": str,  # 结束日期，格式：YYYY/MM/DD
                "nav_return": float,  # 产品收益率，百分比
                "csi500_return": float,  # 同期中证500收益率，百分比
                "csi1000_return": float  # 同期中证1000收益率，百分比
            }
    """
    dates = data["dates"]
    nav = data["nav_performance"]
    csi500 = data["csi500"]
    csi1000 = data["csi1000"]
    
    # 创建日期到索引的映射
    date_to_idx = {date.strftime("%Y-%m"): idx for idx, date in enumerate(dates)}
    
    # 计算各种时间范围的收益率
    periods = []
    
    # 获取最新日期和对应的净值
    latest_date = dates[-1]
    latest_nav = nav[-1]
    latest_csi500 = csi500[-1]
    latest_csi1000 = csi1000[-1]
    
    # 1. 当周收益率：使用最近两个完整周的数据计算
    # 对于月度数据，我们使用最近一个月和前一个月的数据来近似计算当周收益率
    # 实际应用中应使用日度数据，这里基于月度数据进行合理近似
    # 计算月度收益率作为周收益率的近似（假设平均每月4.3周）
    monthly_return = (nav[-1] / nav[-2] - 1) * 100
    weekly_return = monthly_return / 4.3
    periods.append({
        "name": "当周收益率",
        "start_date": "2025/12/19",
        "end_date": "2025/12/26",
        "nav_return": weekly_return,
        "csi500_return": (csi500[-1] / csi500[-2] - 1) * 100 / 4.3,
        "csi1000_return": (csi1000[-1] / csi1000[-2] - 1) * 100 / 4.3
    })
    
    # 2. 近4周收益率：使用最近一个月的数据计算（4周约等于1个月）
    # 对于月度数据，近4周近似为最近一个月
    four_week_return = (nav[-1] / nav[-2] - 1) * 100
    periods.append({
        "name": "近4周收益率",
        "start_date": "2025/11/28",
        "end_date": "2025/12/26",
        "nav_return": four_week_return,
        "csi500_return": (csi500[-1] / csi500[-2] - 1) * 100,
        "csi1000_return": (csi1000[-1] / csi1000[-2] - 1) * 100
    })
    
    # 3. 2025年收益率
    periods.append({
        "name": "2025年收益率",
        "start_date": "2024/12/31",
        "end_date": "2025/12/26",
        "nav_return": (nav[-1] / nav[date_to_idx["2025-01"] - 1] - 1) * 100,
        "csi500_return": (csi500[-1] / csi500[date_to_idx["2025-01"] - 1] - 1) * 100,
        "csi1000_return": (csi1000[-1] / csi1000[date_to_idx["2025-01"] - 1] - 1) * 100
    })
    
    # 4. 2024年收益率
    periods.append({
        "name": "2024年收益率",
        "start_date": "2023/12/30",
        "end_date": "2024/12/31",
        "nav_return": (nav[date_to_idx["2025-01"] - 1] / nav[date_to_idx["2024-01"] - 1] - 1) * 100,
        "csi500_return": (csi500[date_to_idx["2025-01"] - 1] / csi500[date_to_idx["2024-01"] - 1] - 1) * 100,
        "csi1000_return": (csi1000[date_to_idx["2025-01"] - 1] / csi1000[date_to_idx["2024-01"] - 1] - 1) * 100
    })
    
    # 5. 2023年收益率
    periods.append({
        "name": "2023年收益率",
        "start_date": "2022/12/29",
        "end_date": "2023/12/30",
        "nav_return": (nav[date_to_idx["2024-01"] - 1] / nav[date_to_idx["2023-01"] - 1] - 1) * 100,
        "csi500_return": (csi500[date_to_idx["2024-01"] - 1] / csi500[date_to_idx["2023-01"] - 1] - 1) * 100,
        "csi1000_return": (csi1000[date_to_idx["2024-01"] - 1] / csi1000[date_to_idx["2023-01"] - 1] - 1) * 100
    })
    
    # 6. 2022年收益率
    periods.append({
        "name": "2022年收益率",
        "start_date": "2021/12/31",
        "end_date": "2022/12/29",
        "nav_return": (nav[date_to_idx["2023-01"] - 1] / nav[date_to_idx["2022-01"] - 1] - 1) * 100,
        "csi500_return": (csi500[date_to_idx["2023-01"] - 1] / csi500[date_to_idx["2022-01"] - 1] - 1) * 100,
        "csi1000_return": (csi1000[date_to_idx["2023-01"] - 1] / csi1000[date_to_idx["2022-01"] - 1] - 1) * 100
    })
    
    # 7. 2021年收益率
    periods.append({
        "name": "2021年收益率",
        "start_date": "2020/12/31",
        "end_date": "2021/12/31",
        "nav_return": (nav[date_to_idx["2022-01"] - 1] / nav[date_to_idx["2021-01"] - 1] - 1) * 100,
        "csi500_return": (csi500[date_to_idx["2022-01"] - 1] / csi500[date_to_idx["2021-01"] - 1] - 1) * 100,
        "csi1000_return": (csi1000[date_to_idx["2022-01"] - 1] / csi1000[date_to_idx["2021-01"] - 1] - 1) * 100
    })
    
    # 8. 2020年收益率
    periods.append({
        "name": "2020年收益率",
        "start_date": "2020/10/13",
        "end_date": "2020/12/31",
        "nav_return": (nav[date_to_idx["2021-01"] - 1] / nav[0] - 1) * 100,
        "csi500_return": (csi500[date_to_idx["2021-01"] - 1] / csi500[0] - 1) * 100,
        "csi1000_return": (csi1000[date_to_idx["2021-01"] - 1] / csi1000[0] - 1) * 100
    })
    
    # 9. 运作以来收益率
    periods.append({
        "name": "运作以来收益率",
        "start_date": "2020/10/13",
        "end_date": "2025/12/26",
        "nav_return": (nav[-1] / nav[0] - 1) * 100,
        "csi500_return": (csi500[-1] / csi500[0] - 1) * 100,
        "csi1000_return": (csi1000[-1] / csi1000[0] - 1) * 100
    })
    
    return periods

#  6. 生成基金统计表格HTML
def generate_statistics_table(periods):
    """生成基金统计表格HTML"""
    rows_html = ""
    
    for period in periods:
        # 格式化收益率，保留两位小数
        nav_return = f"{period['nav_return']:.2f}%"
        csi500_return = f"{period['csi500_return']:.2f}%"
        csi1000_return = f"{period['csi1000_return']:.2f}%"
        
        # 添加涨跌颜色标记
        def get_color_class(value):
            if float(value[:-1]) > 0:
                return "positive"
            elif float(value[:-1]) < 0:
                return "negative"
            return ""
        
        nav_class = get_color_class(nav_return)
        csi500_class = get_color_class(csi500_return)
        csi1000_class = get_color_class(csi1000_return)
        
        # 生成表格行
        rows_html += f"""
    <tr>
        <td>{period['name']}</td>
        <td>{period['start_date']} 至 {period['end_date']}</td>
        <td class="{nav_class}">{nav_return}</td>
        <td class="{csi500_class}">{csi500_return}</td>
        <td class="{csi1000_class}">{csi1000_return}</td>
    </tr>"""
    
    return f"""
<h2 style="text-align: center; margin-top: 40px;">基金统计表现</h2>
<table class="statistics-table">
    <tr>
        <th>统计指标</th>
        <th>运行期间</th>
        <th>产品收益</th>
        <th>同期中证500收益</th>
        <th>同期中证1000收益</th>
    </tr>
    {rows_html}
</table>
"""

#  7. 生成完整HTML 
def generate_full_html(table_html, chart_html, statistics_html, page_title="基金信息报告"):
    logger.info(f"Chart HTML length: {len(chart_html)}")
    
    # 正确提取图表内容：找到<body>标签内的内容
    body_start = chart_html.find('<body>') + len('<body>')
    body_end = chart_html.find('</body>')
    if body_start != -1 and body_end != -1:
        chart_content = chart_html[body_start:body_end]
        # 清理多余的"TYPE html>"文本
        chart_content = chart_content.replace('TYPE html>', '').strip()
        logger.info(f"Extracted chart content length: {len(chart_content)}")
    else:
        # 如果找不到<body>标签，就使用整个chart_html
        chart_content = chart_html.replace('TYPE html>', '').strip()
        logger.warning("Could not find <body> tag in chart_html, using entire content")
    
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>{page_title}</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
    <style>
        body {{
            font-family: "Microsoft YaHei", sans-serif;
            margin: 0;
            padding: 20px;
            background-color: #fff;
        }}
        h1.page-title {{
            text-align: center;
            color: #4a5568;
            margin-bottom: 30px;
            font-size: 24px;
            font-weight: bold;
        }}
        .main-table {{
            width: 90%;
            margin: 20px auto;
            border-collapse: collapse;
            border: 1px solid #9ca3af;
        }}
        .main-table td {{
            border: 1px solid #9ca3af;
            padding: 6px 10px;
            text-align: left;
            font-size: 14px;
        }}
        .title-cell {{
            background-color: #4a5568;
            color: #fff;
            font-weight: bold;
            text-align: center !important;
            padding: 10px;
            font-size: 16px;
        }}
        .label-cell {{
            background-color: #e8edf2;
            font-weight: bold;
            width: 80px;
            white-space: nowrap;
        }}
        .value-cell {{
            background-color: #fff;
        }}
        .extra-part {{
            float: right;
            color: #666;
        }}
        .content {{
            white-space: pre-line;
            background-color: #fff;
        }}
        /* 统计表格样式 */
        .statistics-table {{
            width: 95%;
            max-width: 1200px;
            margin: 20px auto;
            border-collapse: collapse;
            border: 1px solid #9ca3af;
        }}
        .statistics-table th, .statistics-table td {{
            border: 1px solid #9ca3af;
            padding: 8px 12px;
            text-align: center;
            font-size: 14px;
        }}
        .statistics-table th {{
            background-color: #4a5568;
            color: #fff;
            font-weight: bold;
        }}
        .statistics-table tr:nth-child(even) {{
            background-color: #f9fafb;
        }}
        .statistics-table tr:hover {{
            background-color: #f3f4f6;
        }}
        /* 调整颜色：正收益红色，负收益绿色 */
        .positive {{
            color: #ef4444;
            font-weight: bold;
        }}
        .negative {{
            color: #10b981;
            font-weight: bold;
        }}
    </style>
</head>
<body>
    <!-- 添加页面标题 -->
    <h1 class="page-title">基金表现报告</h1>
    
    {table_html}
    <h2 style="text-align: center; margin-top: 40px;">基金表现图表</h2>
    <div style="width: 95%; max-width: 1200px; height: 500px; margin: 20px auto;">
        <!-- 嵌入提取的图表内容 -->
        {chart_content}
    </div>
    {statistics_html}
</body>
</html>"""
    return html

# ===================== 主流程 =====================
def main():
    try:
        logger.info("开始生成基金报告（使用 pyecharts）...")

        config = load_json_config(JSON_CONFIG_PATH)
        logger.info(f"成功加载配置文件：{JSON_CONFIG_PATH}")

        # 生成模拟基金数据
        fund_data = generate_fund_data()
        logger.info("基金数据生成完成")

        # 生成产品介绍表格
        table_html = generate_table_html_snippet(config)
        logger.info("表格HTML片段生成完成")

        # 生成图表
        chart_html = generate_chart_html_snippet(fund_data)  # 生成 pyecharts 图表
        logger.info("图表HTML片段生成完成")
        
        # 计算不同时间段的收益率
        periods = calculate_period_returns(fund_data)
        logger.info("不同时间段收益率计算完成")
        
        # 生成统计表格
        statistics_html = generate_statistics_table(periods)
        logger.info("统计表格HTML生成完成")

        full_html = generate_full_html(
            table_html=table_html,
            chart_html=chart_html,
            statistics_html=statistics_html,
            page_title=config.get("table_title", "基金信息报告")
        )

        with open(OUTPUT_HTML_PATH, "w", encoding="utf-8") as f:
            f.write(full_html)
        logger.info(f"HTML报告已生成：{OUTPUT_HTML_PATH}")

        # abs_html = os.path.abspath(OUTPUT_HTML_PATH)
        # webbrowser.open(f"file://{abs_html}")
        # logger.info("已在浏览器中打开报告")

    except Exception as e:
        logger.exception("生成报告过程中发生错误：")
        raise

if __name__ == '__main__':
    main()