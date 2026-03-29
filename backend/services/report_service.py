from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import pandas as pd
from fastapi import HTTPException
from sqlalchemy.engine import Engine

import utils.calculator as calculator
import utils.data_loader as data_loader
from core.config import settings
from schemas.report import ReportRequest

logger = logging.getLogger(__name__)


def get_options(engine: Engine) -> dict[str, Any]:
    try:
        product_options = data_loader.get_product_options(engine)
        benchmark_options = data_loader.get_benchmark_options(engine)

        logger.info(
            "Options API返回: Products=%s, Benchmarks=%s",
            len(product_options),
            len(benchmark_options),
        )

        return {
            "products": product_options,
            "benchmarks": benchmark_options,
        }
    except Exception as exc:  # noqa: BLE001
        logger.exception("获取选项失败")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def _fmt_cn_date(dt: datetime | None) -> str:
    if not dt:
        return "--"
    return f"{dt.year}年{dt.month}月{dt.day}日"


def _rebase_series(
    df: pd.DataFrame,
    start_date: datetime,
    mode: str,
    adj_end_date: datetime | None,
    base_value: float = 1.0,
    value_col: str = "net_value",
) -> pd.DataFrame:
    if df.empty:
        return df

    df_slice = df[df["tradingday"] >= start_date].copy()
    if df_slice.empty:
        return df_slice

    if mode == "date_range" and adj_end_date:
        df_slice = df_slice[df_slice["tradingday"] <= adj_end_date]

    if df_slice.empty:
        return df_slice

    start_val = df_slice.iloc[0][value_col]
    if start_val == 0:
        return df_slice

    factor = base_value / start_val
    df_slice[value_col] = df_slice[value_col] * factor
    return df_slice


def _truncate_to_product_end(df: pd.DataFrame, end_date: datetime) -> pd.DataFrame:
    if df.empty:
        return df
    return df[df["tradingday"] <= end_date].copy()


def _merge_and_format(base_df: pd.DataFrame, target_df: pd.DataFrame) -> list[dict[str, Any]]:
    if target_df.empty:
        return []

    merged = pd.merge(base_df, target_df, on="tradingday", how="left")
    merged["tradingday_str"] = merged["tradingday"].dt.strftime("%Y-%m-%d")
    merged = merged.drop(columns=["tradingday"])  # 减少前端处理成本
    merged = merged.astype(object)
    merged = merged.where(pd.notnull(merged), None)
    return merged.to_dict(orient="records")


def _build_remarks(
    product_info: dict[str, Any],
    mode: str,
    benchmark_index: str | None,
    excess_mode_req: str,
    op_start_date_cn: str,
    adj_start_date: datetime,
) -> dict[str, str]:
    formatted_comment1 = ""
    raw_comment1 = product_info.get("element_info", {}).get("comment1", "")
    comment2 = product_info.get("element_info", {}).get("comment2", "")

    db_est_date = product_info.get("establishment_date_cn", "--")
    adj_start_cn = _fmt_cn_date(adj_start_date)

    if raw_comment1 and isinstance(raw_comment1, str):
        try:
            date_for_part2 = db_est_date
            date_for_part3 = op_start_date_cn

            if mode == "start_date":
                date_for_part3 = adj_start_cn
            elif mode == "date_range":
                date_for_part2 = adj_start_cn
                date_for_part3 = adj_start_cn

            if not benchmark_index:
                c1_part1 = ""
                c1_part2 = date_for_part2
                c1_part3 = date_for_part3
                c1_part4 = ""
            else:
                if excess_mode_req == "div":
                    c1_part1 = "超额收益以除法计算，即，超额收益=(基金收益+1)/(基准收益+1)-1; "
                else:
                    c1_part1 = "超额收益以减法计算，即，超额收益=基金收益 - 基准收益"

                c1_part2 = date_for_part2
                c1_part3 = date_for_part3
                c1_part4 = "超额"

            formatted_comment1 = (
                raw_comment1.replace("@", c1_part1, 1)
                .replace("@", c1_part2, 1)
                .replace("@", c1_part3, 1)
                .replace("@", c1_part4, 1)
            )
        except Exception:  # noqa: BLE001
            logger.exception("备注替换失败")
            formatted_comment1 = raw_comment1

    return {
        "comment1": formatted_comment1,
        "comment2": comment2,
    }


def generate_report(payload: ReportRequest, engine: Engine) -> dict[str, Any]:
    product_name = payload.product_name
    benchmark_index = payload.benchmark_index
    mode = payload.mode
    start_date_req = payload.start_date
    end_date_req = payload.end_date
    excess_mode_req = payload.excess_mode
    excess_mode_val = 1 if excess_mode_req == "div" else 2

    logger.info(
        "收到请求: Product=%s, Benchmark=%s, Mode=%s, Start=%s, End=%s, ExcessMode=%s",
        product_name,
        benchmark_index,
        mode,
        start_date_req,
        end_date_req,
        excess_mode_req,
    )

    product_info = data_loader.get_product_info(engine, product_name)

    df_product = data_loader.load_product_data(engine, product_name)
    if df_product.empty:
        raise HTTPException(status_code=404, detail="Product data not found")

    product_start_date = df_product["tradingday"].min()
    op_start_date = df_product.iloc[0]["tradingday"] if not df_product.empty else product_start_date
    op_start_date_cn = _fmt_cn_date(op_start_date)

    adj_start_date, adj_end_date, warning_msg = data_loader.validate_and_adjust_dates(
        df_product,
        start_date=start_date_req if mode in ["start_date", "date_range"] else None,
        end_date=end_date_req if mode == "date_range" else None,
    )

    if not adj_start_date:
        adj_start_date = product_start_date
    if not adj_end_date:
        adj_end_date = df_product["tradingday"].max()

    index_load_start = product_start_date
    if mode in {"start_date", "date_range"}:
        index_load_start = adj_start_date

    df_benchmark = pd.DataFrame()
    df_default = pd.DataFrame()

    if benchmark_index:
        df_benchmark = data_loader.load_index_data(engine, benchmark_index, index_load_start)
    else:
        df_default = data_loader.load_index_data(engine, settings.default_index_id, index_load_start)

    processed_product = df_product.copy()
    processed_benchmark = df_benchmark.copy()
    processed_default = df_default.copy()

    if mode == "start_date":
        prod_row = processed_product[processed_product["tradingday"] == adj_start_date]
        if not prod_row.empty:
            target_base = prod_row.iloc[0]["new_net_value"]
        else:
            prod_slice_temp = processed_product[processed_product["tradingday"] >= adj_start_date]
            target_base = prod_slice_temp.iloc[0]["new_net_value"] if not prod_slice_temp.empty else 1.0

        if not processed_benchmark.empty:
            processed_benchmark = _rebase_series(
                processed_benchmark,
                adj_start_date,
                mode,
                adj_end_date,
                target_base,
                "net_value",
            )
        if not processed_default.empty:
            processed_default = _rebase_series(
                processed_default,
                adj_start_date,
                mode,
                adj_end_date,
                target_base,
                "net_value",
            )

    elif mode == "date_range":
        processed_product = _rebase_series(
            processed_product,
            adj_start_date,
            mode,
            adj_end_date,
            1.0,
            "new_net_value",
        )
        if not processed_benchmark.empty:
            processed_benchmark = _rebase_series(
                processed_benchmark,
                adj_start_date,
                mode,
                adj_end_date,
                1.0,
                "net_value",
            )
        if not processed_default.empty:
            processed_default = _rebase_series(
                processed_default,
                adj_start_date,
                mode,
                adj_end_date,
                1.0,
                "net_value",
            )

    if not processed_product.empty:
        real_product_end_date = processed_product["tradingday"].max()
        processed_benchmark = _truncate_to_product_end(processed_benchmark, real_product_end_date)
        processed_default = _truncate_to_product_end(processed_default, real_product_end_date)

    df_excess = pd.DataFrame()
    if not processed_benchmark.empty:
        df_excess = calculator.calculate_excess_series(
            processed_product,
            processed_benchmark,
            mode=excess_mode_val,
        )

        if mode == "start_date" and not df_excess.empty:
            prod_row_ex = processed_product[processed_product["tradingday"] == adj_start_date]
            if not prod_row_ex.empty:
                tb_excess = prod_row_ex.iloc[0]["new_net_value"]
            else:
                prod_slice_temp = processed_product[processed_product["tradingday"] >= adj_start_date]
                tb_excess = prod_slice_temp.iloc[0]["new_net_value"] if not prod_slice_temp.empty else 1.0
            df_excess["excess_net_value"] = df_excess["excess_net_value"] * tb_excess

    all_dates = set(processed_product["tradingday"])
    if not processed_benchmark.empty:
        all_dates.update(processed_benchmark["tradingday"])
    if not processed_default.empty:
        all_dates.update(processed_default["tradingday"])
    if not df_excess.empty:
        all_dates.update(df_excess["tradingday"])

    sorted_dates = sorted(list(all_dates))

    if sorted_dates:
        filter_start = sorted_dates[0]
        filter_end = sorted_dates[-1]
        calendar_df = data_loader.get_calendar_data(engine, filter_start, filter_end)

        if not calendar_df.empty:
            weekend_dates = set(calendar_df[calendar_df["ifweekend"] == 1]["calendarday"])
            filtered_dates = []
            for i, current_date in enumerate(sorted_dates):
                if i == 0 or i == len(sorted_dates) - 1:
                    filtered_dates.append(current_date)
                    continue
                if mode != "none" and current_date == adj_start_date:
                    filtered_dates.append(current_date)
                    continue
                if current_date in weekend_dates:
                    filtered_dates.append(current_date)
            sorted_dates = filtered_dates

    df_dates = pd.DataFrame({"tradingday": sorted_dates})

    charts_data = {
        "dates": [d.strftime("%Y-%m-%d") for d in sorted_dates],
        "product": _merge_and_format(df_dates, processed_product),
        "benchmark": _merge_and_format(df_dates, processed_benchmark),
        "index_default": _merge_and_format(df_dates, processed_default),
        "excess": _merge_and_format(df_dates, df_excess),
    }

    calc_start = product_start_date
    calc_end = df_product["tradingday"].max()

    if mode == "start_date":
        calc_start = adj_start_date
    elif mode == "date_range":
        calc_start = adj_start_date
        calc_end = adj_end_date

    summary_data = calculator.compute_performance_summary(
        engine,
        processed_product,
        df_benchmark=processed_benchmark,
        df_default=processed_default,
        calendar_loader=data_loader.get_calendar_data,
        custom_start_date=calc_start,
        custom_end_date=calc_end,
        excess_mode=excess_mode_val,
    )

    if mode == "date_range":
        product_info["establishment_date_cn"] = _fmt_cn_date(adj_start_date)
        end_row = df_product[df_product["tradingday"] == adj_end_date]
        if not end_row.empty:
            row_data = end_row.iloc[0]
            product_info["latest_asset"] = row_data.get("net_asset", 0)
            product_info["latest_net_value"] = row_data.get("new_net_value", 0)
            product_info["cum_net_value"] = row_data.get("cum_net_value", 0)
            product_info["latest_date_cn"] = _fmt_cn_date(adj_end_date)
        else:
            logger.warning("无法找到截止日期 %s 的产品数据，保持使用最新数据", adj_end_date)

    remarks = _build_remarks(
        product_info=product_info,
        mode=mode,
        benchmark_index=benchmark_index,
        excess_mode_req=excess_mode_req,
        op_start_date_cn=op_start_date_cn,
        adj_start_date=adj_start_date,
    )

    return {
        "info": product_info,
        "charts": charts_data,
        "summary": summary_data,
        "adjusted_dates": {
            "start_date": adj_start_date.strftime("%Y-%m-%d") if adj_start_date else None,
            "end_date": adj_end_date.strftime("%Y-%m-%d") if adj_end_date else None,
            "message": warning_msg,
        },
        "remarks": remarks,
    }
