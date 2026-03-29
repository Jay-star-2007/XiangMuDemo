from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from db.models import CommCalendar, ProductElement, ProductNetvalueCustodian, QtIndexQuote, StockMap


class BaseRepository:
    def __init__(self, session: Session):
        self.session = session


@dataclass
class ProductInfoData:
    product_id: str
    latest_date: datetime | None
    establishment_date: datetime | None
    element_info: dict
    fund_name: str
    latest_asset: float
    latest_net_value: float
    cum_net_value: float


class ProductRepository(BaseRepository):
    def get_product_id_by_cn_name(self, product_name: str) -> str | None:
        return self.session.scalar(
            select(ProductNetvalueCustodian.product_account_name)
            .where(ProductNetvalueCustodian.product_account_name_cn == product_name)
            .limit(1)
        )

    def get_product_info_data(self, product_name: str) -> ProductInfoData | None:
        product_id = self.get_product_id_by_cn_name(product_name)
        if not product_id:
            return None

        latest_date = self.session.scalar(
            select(func.max(ProductNetvalueCustodian.tradingday)).where(
                ProductNetvalueCustodian.product_account_name == product_id
            )
        )

        establishment_date = self.session.scalar(
            select(func.min(ProductNetvalueCustodian.tradingday)).where(
                ProductNetvalueCustodian.product_account_name == product_id
            )
        )

        element_obj = self.session.scalar(
            select(ProductElement)
            .where(ProductElement.product_account_name == product_id)
            .limit(1)
        )

        element_info = {}
        fund_name = ""
        if element_obj:
            element_info = {k: v for k, v in vars(element_obj).items() if not k.startswith("_")}
            for k, v in element_info.items():
                if hasattr(v, "isoformat"):
                    element_info[k] = v.isoformat()
            fund_name = element_info.get("fund_name", "")

        latest_asset = 0.0
        latest_net_value = 0.0
        cum_net_value = 0.0

        if latest_date:
            latest_row = self.session.scalar(
                select(ProductNetvalueCustodian)
                .where(
                    ProductNetvalueCustodian.product_account_name == product_id,
                    ProductNetvalueCustodian.tradingday == latest_date,
                )
                .limit(1)
            )
            if latest_row:
                latest_asset = float(latest_row.net_asset or 0.0)
                latest_net_value = float(latest_row.net_value or 0.0)
                cum_net_value = float(latest_row.cum_net_value or 0.0)

        return ProductInfoData(
            product_id=product_id,
            latest_date=latest_date,
            establishment_date=establishment_date,
            element_info=element_info,
            fund_name=fund_name,
            latest_asset=latest_asset,
            latest_net_value=latest_net_value,
            cum_net_value=cum_net_value,
        )

    def get_product_rows(self, product_name: str) -> list[tuple]:
        return self.session.execute(
            select(
                ProductNetvalueCustodian.tradingday,
                ProductNetvalueCustodian.product_account_name_cn,
                ProductNetvalueCustodian.net_asset,
                ProductNetvalueCustodian.net_value,
                ProductNetvalueCustodian.cum_net_value,
            )
            .where(ProductNetvalueCustodian.product_account_name_cn == product_name)
            .order_by(ProductNetvalueCustodian.tradingday.asc())
        ).all()


class IndexRepository(BaseRepository):
    def get_index_rows(self, stock_id: str, start_date) -> list[tuple]:
        return self.session.execute(
            select(
                QtIndexQuote.tradingday,
                QtIndexQuote.stock_id,
                QtIndexQuote.closeprice,
                QtIndexQuote.ret,
            )
            .where(
                QtIndexQuote.stock_id == stock_id,
                QtIndexQuote.tradingday >= start_date,
            )
            .order_by(QtIndexQuote.tradingday.asc())
        ).all()


class CalendarRepository(BaseRepository):
    def get_calendar_rows(self, start_date, end_date) -> list[tuple]:
        return self.session.execute(
            select(
                CommCalendar.calendarday,
                CommCalendar.ifweekend,
                CommCalendar.ifyearend,
                CommCalendar.ifmonthend,
            )
            .where(
                CommCalendar.calendarday >= start_date,
                CommCalendar.calendarday <= end_date,
            )
            .order_by(CommCalendar.calendarday.asc())
        ).all()


class OptionRepository(BaseRepository):
    def get_product_options_rows(self) -> list[tuple]:
        return self.session.execute(
            select(
                ProductNetvalueCustodian.product_account_name,
                ProductNetvalueCustodian.product_account_name_cn,
            ).distinct()
        ).all()

    def get_benchmark_options_rows(self) -> list[tuple]:
        return self.session.execute(
            select(StockMap.stock_id, StockMap.stock_name)
        ).all()
