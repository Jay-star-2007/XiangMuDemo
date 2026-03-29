from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


DateMode = Literal["none", "start_date", "date_range"]
ExcessMode = Literal["div", "sub"]


class ReportRequest(BaseModel):
    product_name: str = Field(..., min_length=1, description="产品名称")
    benchmark_index: str | None = Field(default=None, description="对比指数ID")
    mode: DateMode = Field(default="none", description="日期模式")
    start_date: str | None = Field(default=None, description="开始日期 YYYY-MM-DD")
    end_date: str | None = Field(default=None, description="结束日期 YYYY-MM-DD")
    excess_mode: ExcessMode = Field(default="div", description="超额模式: div|sub")


class OptionsResponse(BaseModel):
    products: list[dict[str, Any]]
    benchmarks: list[dict[str, Any]]


class ReportResponse(BaseModel):
    info: dict[str, Any]
    charts: dict[str, Any]
    summary: list[dict[str, Any]]
    adjusted_dates: dict[str, Any]
    remarks: dict[str, Any]
