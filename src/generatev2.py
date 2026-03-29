#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
基金报告生成器 v2
- 输入：src/fund_info.json
- 输出：
    - generate/fund_chart_<timestamp>.png
    - output/fund_report_<timestamp>.html
    - log/generate_report_<timestamp>.log
    使用的是matplotlib生成图表
"""

import json
import os
import sys
import logging
from datetime import datetime
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import webbrowser

# ===================== 路径配置（自动推导） =====================
# 获取当前脚本所在目录（src/）
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# 项目根目录（proj/）
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

# 构建各子目录路径
SRC_DIR = SCRIPT_DIR
GENERATE_DIR = os.path.join(PROJECT_ROOT, "generate")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
LOG_DIR = os.path.join(PROJECT_ROOT, "log")

# 确保输出目录存在
os.makedirs(GENERATE_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

# 时间戳（用于文件命名）
TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")

# 文件路径（带时间戳）
JSON_CONFIG_PATH = os.path.join(SRC_DIR, "fund_info.json")
CHART_IMAGE_PATH = os.path.join(GENERATE_DIR, f"fund_chart_{TIMESTAMP}.png")
OUTPUT_HTML_PATH = os.path.join(OUTPUT_DIR, f"fund_report_{TIMESTAMP}.html")
LOG_FILE_PATH = os.path.join(LOG_DIR, f"generate_report_{TIMESTAMP}.log")

# ===================== 日志配置 =====================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE_PATH, encoding="utf-8"),
        logging.StreamHandler(sys.stdout)  # 同时输出到控制台
    ]
)
logger = logging.getLogger(__name__)

# ===================== 1. 读取JSON配置 =====================
def load_json_config(file_path):
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"配置文件不存在：{file_path}")
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)

# ===================== 2. 生成表格HTML片段 =====================
def generate_table_html_snippet(config):
    left_group = config["left_group"]
    right_group = config["right_group"]

    open_rule_value = None
    left_content = ""
    for item in left_group:
        key = list(item.keys())[0]
        value = item[key]
        if key == "开放规则":
            open_rule_value = value
        else:
            left_content += f"<tr><td><strong>{key}</strong></td><td>{value}</td></tr>"

    right_content = ""
    for item in right_group:
        key = list(item.keys())[0]
        value = item[key]
        if isinstance(value, dict):
            if key in ("最新总规模", "累计净值"):
                part1 = value.get("value", "")
                part2 = value.get("unit") or value.get("date", "")
                display_value = f"{part1}&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;{part2}"
            else:
                display_value = str(value)
            right_content += f"<tr><td><strong>{key}</strong></td><td>{display_value}</td></tr>"
        else:
            right_content += f"<tr><td><strong>{key}</strong></td><td>{value}</td></tr>"

    open_rule_html = ""
    if open_rule_value is not None:
        open_rule_html = f"""
        <tr>
            <td colspan="4" style="background-color: #f9f9f9; padding: 8px;">
                <strong>开放规则</strong>：<span class="content">{open_rule_value}</span>
            </td>
        </tr>
        """

    table_title = config["table_title"]
    return f"""
<table class="main-table">
    <tr>
        <td class="title-cell" colspan="4">{table_title}</td>
    </tr>
    {open_rule_html}
    <tr>
        <td colspan="4" style="padding: 0;">
            <div class="split-container">
                <table class="sub-table left-subtable">
                    {left_content}
                </table>
                <table class="sub-table">
                    {right_content}
                </table>
            </div>
        </td>
    </tr>
</table>
"""

# ===================== 3. 生成并保存图表 =====================
def generate_and_save_chart(image_path):
# 支持中文显示
    plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
    plt.rcParams['axes.unicode_minus'] = False  # 正常显示负号（如 -5%）

    dates = pd.date_range(start="2020-09", end="2025-12", freq='MS')
    n = len(dates)

    np.random.seed(42)
    fund_scale = 30000 + np.random.normal(0, 2000, n).cumsum()
    nav_performance = (1 + np.random.normal(0.01, 0.03, n)).cumprod()
    csi500 = (1 + np.random.normal(0.008, 0.04, n)).cumprod()
    csi1000 = (1 + np.random.normal(0.007, 0.05, n)).cumprod()

    fig, ax1 = plt.subplots(figsize=(14, 6))
    ax1.fill_between(dates, fund_scale, color='lightblue', alpha=0.6, label='基金总规模（万元）')
    # ax1.plot(dates, fund_scale, color='tab:blue')这是蓝色线
    ax1.set_ylabel('基金总规模（万元）', color='tab:blue')
    ax1.tick_params(axis='y', labelcolor='tab:blue')
    ax1.grid(True, linestyle='--', alpha=0.5)

    ax2 = ax1.twinx()
    ax2.plot(dates, nav_performance, color='red', linewidth=2, label='净值表现')
    ax2.plot(dates, csi500, color='green', linestyle='--', label='中证500')
    ax2.plot(dates, csi1000, color='purple', linestyle='--', label='中证1000')
    ax2.set_ylabel('净值表现', color='red')
    ax2.tick_params(axis='y', labelcolor='red')

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax2.legend(lines1 + lines2, labels1 + labels2, loc='upper left')

    plt.tight_layout()
    plt.savefig(image_path, dpi=150, bbox_inches='tight')
    plt.close()
    logger.info(f"图表已保存：{image_path}")

# ===================== 4. 生成完整HTML =====================
def generate_full_html(table_html, chart_img_path, page_title="基金信息报告"):
    # 注意：HTML 中引用的图片路径必须是相对于 HTML 文件的路径
    # 因为 HTML 在 output/，图片在 generate/，所以需要 ../generate/xxx.png
    relative_img_path = os.path.relpath(chart_img_path, OUTPUT_DIR).replace("\\", "/")
    img_tag = f'<img src="{relative_img_path}" alt="基金表现图表" style="width: 95%; max-width: 1200px; margin: 20px auto; display: block;">'

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>{page_title}</title>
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
            border: 1px solid #000;
        }}
        .title-cell {{
            background-color: #ccc;
            font-weight: bold;
            text-align: center;
            padding: 10px;
            font-size: 16px;
        }}
        .split-container {{
            display: flex;
        }}
        .sub-table {{
            width: 50%;
            border-collapse: collapse;
        }}
        .left-subtable {{
            border-right: 1px solid #000;
        }}
        .sub-table td {{
            border: 1px solid #000;
            padding: 8px;
            text-align: left;
        }}
        .sub-table td strong {{
            min-width: 100px;
            display: inline-block;
        }}
        .content {{
            white-space: pre-line;
        }}
    </style>
</head>
<body>
    {table_html}
    <h2 style="text-align: center; margin-top: 40px;">基金表现图表</h2>
    {img_tag}
</body>
</html>"""
    return html

# ===================== 主流程 =====================
def main():
    try:
        logger.info("开始生成基金报告...")

        # 1. 加载配置
        config = load_json_config(JSON_CONFIG_PATH)
        logger.info(f"成功加载配置文件：{JSON_CONFIG_PATH}")

        # 2. 生成表格
        table_html = generate_table_html_snippet(config)
        logger.info("表格HTML片段生成完成")

        # 3. 生成图表
        generate_and_save_chart(CHART_IMAGE_PATH)

        # 4. 生成完整HTML
        full_html = generate_full_html(
            table_html=table_html,
            chart_img_path=CHART_IMAGE_PATH,
            page_title=config.get("table_title", "基金信息报告")
        )

        # 5. 保存HTML
        with open(OUTPUT_HTML_PATH, "w", encoding="utf-8") as f:
            f.write(full_html)
        logger.info(f"HTML报告已生成：{OUTPUT_HTML_PATH}")

        # 6. 自动打开浏览器（可选）
        abs_html = os.path.abspath(OUTPUT_HTML_PATH)
        webbrowser.open(f"file://{abs_html}")
        logger.info("已在浏览器中打开报告")

    except Exception as e:
        logger.exception("生成报告过程中发生错误：")
        raise

if __name__ == '__main__':
    main()