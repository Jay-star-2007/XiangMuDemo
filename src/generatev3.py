#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
基金报告生成器 v3 (使用 pyecharts)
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
import webbrowser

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

#  3. 使用 pyecharts 生成图表 HTML 片段 
def generate_chart_html_snippet():
    from pyecharts import options as opts
    from pyecharts.charts import Line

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

    # 创建图表
    line = Line(init_opts=opts.InitOpts(width="100%", height="500px"))
    line.add_xaxis(date_strs)

    # 左 Y 轴：基金总规模（面积图）
    line.add_yaxis(
        "基金总规模（万元）",
        fund_scale.tolist(),
        yaxis_index=0, # 对应0号Y轴
        color="#5470c6",
        areastyle_opts=opts.AreaStyleOpts(opacity=0.6, color="#5470c6"), # 启用面积填充
        label_opts=opts.LabelOpts(is_show=False), # 不显示数据点数值
        linestyle_opts=opts.LineStyleOpts(width=0),# 隐藏边框线，只留填充
        symbol="none",  # 隐藏数据点标记
    )

    # 右 Y 轴系列
    line.add_yaxis(
        "净值表现",
        nav_performance.tolist(),
        yaxis_index=1, # 对应右侧Y轴
        color="red",
        label_opts=opts.LabelOpts(is_show=False),
        linestyle_opts=opts.LineStyleOpts(width=2),
        symbol="none",  # 隐藏数据点标记
    )
    line.add_yaxis(
        "中证500",
        csi500.tolist(),
        yaxis_index=1,
        color="green",
        label_opts=opts.LabelOpts(is_show=False),
        linestyle_opts=opts.LineStyleOpts(type_="dashed"),
        symbol="none",  # 隐藏数据点标记
    )
    line.add_yaxis(
        "中证1000",
        csi1000.tolist(),
        yaxis_index=1,
        color="purple",
        label_opts=opts.LabelOpts(is_show=False),
        linestyle_opts=opts.LineStyleOpts(type_="dashed"),
        symbol="none",  # 隐藏数据点标记
    )

    # 全局配置：主 Y 轴（左轴）
    line.set_global_opts(
        # 标题配置项
        title_opts=opts.TitleOpts(title="基金表现图表", pos_left="center"),
        # 提示框组件配置项，在鼠标移动到图表上时显示数据
        tooltip_opts=opts.TooltipOpts(trigger="axis"),
        # 图例组件配置项,在左侧
        legend_opts=opts.LegendOpts(pos_left="left"),
        xaxis_opts=opts.AxisOpts(type_="category", boundary_gap=False),
        yaxis_opts=opts.AxisOpts(
            type_="value",
            name="基金总规模（万元）",
            name_location="middle",
            name_gap=40,# 名称与轴线之间的距离
            name_textstyle_opts=opts.TextStyleOpts(color="#5470c6"),# 设置名称文本样式颜色
            axislabel_opts=opts.LabelOpts(color="#5470c6"),# 设置轴标签颜色
            splitline_opts=opts.SplitLineOpts(
                is_show=True, # 显示分割线
                linestyle_opts=opts.LineStyleOpts(type_="dashed", opacity=0.5)# 设置分割线为虚线并调整透明度
            ),
        ),
    )

    # 手动扩展第二个 Y 轴（右轴）
    line.extend_axis(
        yaxis=opts.AxisOpts(
            type_="value",
            name="净值表现",
            name_location="middle",
            name_gap=50,
            name_textstyle_opts=opts.TextStyleOpts(color="red"),
            axislabel_opts=opts.LabelOpts(color="red"),
            position="right",
        )
    )
    # 将图表对象转换为可嵌入 HTML 的字符串
    chart_html = line.render_embed()
    logger.info("pyecharts 图表 HTML 片段生成完成")
    return chart_html

#  4. 生成完整HTML 
def generate_full_html(table_html, chart_html, page_title="基金信息报告"):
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
        #chart-container {{
            width: 95%;
            max-width: 1200px;
            height: 500px;
            margin: 20px auto;
        }}
    </style>
</head>
<body>
    {table_html}
    <h2 style="text-align: center; margin-top: 40px;">基金表现图表</h2>
    <div id="chart-container">
        {chart_html}
    </div>
</body>
</html>"""
    return html

# ===================== 主流程 =====================
def main():
    try:
        logger.info("开始生成基金报告（使用 pyecharts）...")

        config = load_json_config(JSON_CONFIG_PATH)
        logger.info(f"成功加载配置文件：{JSON_CONFIG_PATH}")

        table_html = generate_table_html_snippet(config)
        logger.info("表格HTML片段生成完成")

        chart_html = generate_chart_html_snippet()  # 生成 pyecharts 图表
        logger.info("图表HTML片段生成完成")

        full_html = generate_full_html(
            table_html=table_html,
            chart_html=chart_html,
            page_title=config.get("table_title", "基金信息报告")
        )

        with open(OUTPUT_HTML_PATH, "w", encoding="utf-8") as f:
            f.write(full_html)
        logger.info(f"HTML报告已生成：{OUTPUT_HTML_PATH}")

        abs_html = os.path.abspath(OUTPUT_HTML_PATH)
        webbrowser.open(f"file://{abs_html}")
        logger.info("已在浏览器中打开报告")

    except Exception as e:
        logger.exception("生成报告过程中发生错误：")
        raise

if __name__ == '__main__':
    main()