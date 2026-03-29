from sqlalchemy import Date, DateTime, Float, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class ProductNetvalueCustodian(Base):
    __tablename__ = "product_netvalue_custodian"

    product_account_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    tradingday: Mapped[DateTime] = mapped_column(DateTime, primary_key=True)

    product_account_name_cn: Mapped[str | None] = mapped_column(String(255), nullable=True)
    net_asset: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    cum_net_value: Mapped[float | None] = mapped_column(Float, nullable=True)


class ProductElement(Base):
    __tablename__ = "product_element"

    product_account_name: Mapped[str] = mapped_column(String(255), primary_key=True)

    fund_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fund_manager: Mapped[str | None] = mapped_column(String(255), nullable=True)
    policy_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fund_custodian: Mapped[str | None] = mapped_column(String(255), nullable=True)
    Investment_manager: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sales_organization: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fund_duration: Mapped[str | None] = mapped_column(String(255), nullable=True)
    open_rules: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    comment1: Mapped[str | None] = mapped_column(String(4000), nullable=True)
    comment2: Mapped[str | None] = mapped_column(String(4000), nullable=True)


class QtIndexQuote(Base):
    __tablename__ = "qt_indexquote"

    stock_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tradingday: Mapped[DateTime] = mapped_column(DateTime, primary_key=True)

    closeprice: Mapped[float | None] = mapped_column(Float, nullable=True)
    ret: Mapped[float | None] = mapped_column(Float, nullable=True)


class StockMap(Base):
    __tablename__ = "stock_map"

    stock_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    stock_name: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CommCalendar(Base):
    __tablename__ = "comm_calendar"

    calendarday: Mapped[Date] = mapped_column(Date, primary_key=True)
    ifweekend: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ifyearend: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ifmonthend: Mapped[int | None] = mapped_column(Integer, nullable=True)
